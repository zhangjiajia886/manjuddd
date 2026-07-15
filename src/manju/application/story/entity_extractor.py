"""从整集剧本抽取角色/场景，并由 LLM 依据模板规范扩写为真正的 prompt 实例。

对应 Phase 3「小说→剧本」后的实体化编排。关键设计（修正版）：

模板（PromptKind.CHARACTER / SCENE）本身是**写给文本大模型的产出指令**——它规定了
一版文生图提示词应覆盖的全部维度（人设、外形、光影、质量前缀、负向约束等），并以
``{{占位符}}`` 标注「此处应由剧本内容填充」。因此本编排不是在本地做字符串替换，而是：

1. 把模板 body 作为「产出规范」连同整集剧本一起交给 LLM；
2. LLM 通读剧本，为每个出场角色/场景**扩写出最终的、无任何占位符的文生图提示词**
   （正向 prompt + 负向 prompt），风格锚点统一使用模板的 style_preset；
3. 每条最终提示词落库为 PromptAsset（可版本化/评分/锁定），场景另建 SceneAsset 关联。

这样「模板 = 骨架，LLM 往里填内容 → 真正的 prompt 实例」，且实例入库可管理。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from manju.application.model_governance.gateways import GatewayRequest, ModelGateway
from manju.application.ports import (
    PromptAssetRepository,
    PromptTemplateRepository,
    SceneAssetRepository,
)
from manju.domain.prompt_asset import (
    PromptAsset,
    PromptKind,
    PromptTargetRef,
    PromptTemplateRef,
)
from manju.domain.prompt_template import PromptTemplate
from manju.domain.scene import SceneAsset
from manju.domain.story import EpisodeScript

CALL_POINT_ID = "episode_script.render_prompts"

_SYSTEM_PROMPT = (
    "你是资深 3D 漫剧美术指导与提示词工程师。你会拿到一份「提示词产出规范（模板）」"
    "和一集剧本。你需要严格遵循规范覆盖的所有维度，为剧本中的目标对象逐一扩写出"
    "最终的、可直接投喂文生图模型的完整提示词。"
    "所有 {{占位符}} 必须替换为依据剧本的具体内容，最终成品中不得残留任何占位符；"
    "剧本未明确处按题材与基调做合理且克制的补全，不臆造原文没有的关键设定。"
)


@dataclass
class ExtractionResult:
    """抽取编排产物：新建并已落库的角色/场景 prompt 实例与场景资产。"""

    character_prompts: list[PromptAsset] = field(default_factory=list)
    scene_prompts: list[PromptAsset] = field(default_factory=list)
    scene_assets: list[SceneAsset] = field(default_factory=list)


class ScriptEntityExtractor:
    """从整集剧本抽取角色/场景并渲染为 prompt 实例的编排器。"""

    def __init__(
        self,
        gateway: ModelGateway,
        provider_id: str,
        model_id: str,
        prompt_templates: PromptTemplateRepository,
        prompt_assets: PromptAssetRepository,
        scene_assets: SceneAssetRepository,
        temperature: float = 0.6,
    ) -> None:
        if not model_id:
            raise ValueError("ScriptEntityExtractor requires a model_id")
        self._gateway = gateway
        self._provider_id = provider_id
        self._model_id = model_id
        self._prompt_templates = prompt_templates
        self._prompt_assets = prompt_assets
        self._scene_assets = scene_assets
        self._temperature = temperature

    def extract(self, project_id: str, script: EpisodeScript) -> ExtractionResult:
        """由 LLM 依据模板为本集角色/场景扩写 prompt 实例并落库，返回新建集合。"""
        if not project_id:
            raise ValueError("project_id is required")
        character_tpl = self._prompt_templates.get("character_prompt")
        scene_tpl = self._prompt_templates.get("scene_prompt")
        if character_tpl is None or scene_tpl is None:
            raise ValueError(
                "缺少 CHARACTER/SCENE prompt 模板，请确认启动 seed 已入库"
            )

        result = ExtractionResult()
        script_text = _script_to_text(script)

        for item in self._render_entities(character_tpl, script_text, "角色"):
            name = str(item.get("name", "")).strip()
            prompt_text = str(item.get("prompt", "")).strip()
            if not name or not prompt_text:
                continue
            asset = self._build_asset(
                project_id=project_id,
                template=character_tpl,
                target=PromptTargetRef(kind=PromptKind.CHARACTER, target_id=name),
                rendered_text=prompt_text,
                negative_text=str(item.get("negative_prompt", "")).strip(),
                filled_values={"character_name": name},
            )
            self._prompt_assets.add(asset)
            result.character_prompts.append(asset)

        for item in self._render_entities(scene_tpl, script_text, "场景"):
            name = str(item.get("name", "")).strip()
            prompt_text = str(item.get("prompt", "")).strip()
            if not name or not prompt_text:
                continue
            scene_asset = SceneAsset.create(
                project_id=project_id,
                name=name,
                description=str(item.get("description", "")).strip(),
            )
            asset = self._build_asset(
                project_id=project_id,
                template=scene_tpl,
                target=PromptTargetRef(kind=PromptKind.SCENE, target_id=scene_asset.id),
                rendered_text=prompt_text,
                negative_text=str(item.get("negative_prompt", "")).strip(),
                filled_values={"scene_name": name},
            )
            scene_asset.attach_prompt(asset.logical_id)
            self._prompt_assets.add(asset)
            self._scene_assets.add(scene_asset)
            result.scene_prompts.append(asset)
            result.scene_assets.append(scene_asset)

        return result

    def _build_asset(
        self,
        project_id: str,
        template: PromptTemplate,
        target: PromptTargetRef,
        rendered_text: str,
        negative_text: str,
        filled_values: dict[str, str],
    ) -> PromptAsset:
        return PromptAsset.create_from_template(
            project_id=project_id,
            target_ref=target,
            template_ref=PromptTemplateRef(
                template_id=template.template_id, version=template.version
            ),
            rendered_text=rendered_text,
            filled_values=filled_values,
            negative_text=negative_text or template.negative_preset,
        )

    def _render_entities(
        self, template: PromptTemplate, script_text: str, entity_label: str
    ) -> list[dict]:
        """一次 LLM 调用，依据模板为剧本中全部同类对象扩写最终提示词，返回条目数组。"""
        request = GatewayRequest(
            call_point_id=CALL_POINT_ID,
            provider_id=self._provider_id,
            model_id=self._model_id,
            payload={
                "messages": [
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": self._build_prompt(
                            template, script_text, entity_label
                        ),
                    },
                ],
                "temperature": self._temperature,
            },
        )
        response = self._gateway.invoke(request)
        text = str(response.output.get("text", "")) if response.output else ""
        items = _parse_json_array(text)
        if items is None:
            raise ValueError(f"模型未返回可解析的{entity_label}提示词 JSON 数组")
        return [item for item in items if isinstance(item, dict)]

    def _build_prompt(
        self, template: PromptTemplate, script_text: str, entity_label: str
    ) -> str:
        style = template.style_preset or "3D 精品渲染，全剧统一风格"
        extra = (
            '，并附一句话中文 "description" 概述该场景'
            if entity_label == "场景"
            else ""
        )
        return (
            f"【提示词产出规范（模板）】\n{template.body}\n\n"
            f"【本集剧本】\n{script_text}\n\n"
            f"【统一风格锚点】{style}\n\n"
            f"【任务】请通读剧本，识别其中出现的每一个{entity_label}，"
            f"并严格按上面的产出规范，为每个{entity_label}扩写一版最终的、"
            f"可直接用于文生图的完整提示词。把规范里的所有 {{{{占位符}}}} 替换为"
            f"依据剧本的具体内容，成品中不得残留任何占位符。\n"
            f"只输出一个 JSON 数组，不要包含任何解释或 Markdown 代码块标记，"
            f"数组每个元素形如："
            f'{{"name": "{entity_label}名称", "prompt": "最终正向提示词（含统一风格与质量前缀）", '
            f'"negative_prompt": "负向约束"{extra}}}。'
            f"{entity_label}名称需与剧本中的称呼一致。"
        )


def _script_to_text(script: EpisodeScript) -> str:
    lines: list[str] = []
    intent = script.creative_intent
    lines.append(
        f"题材：{intent.genre}｜基调：{intent.tone}｜平台：{intent.platform}"
    )
    if script.structure.hook:
        lines.append(f"开场钩子：{script.structure.hook}")
    for beat in script.beats:
        lines.append(f"- 第{beat.index}拍：{beat.summary}")
        for d in beat.dialogue_lines:
            who = d.character or "旁白"
            lines.append(f"    {who}：{d.text}")
    return "\n".join(lines)


def _parse_json_array(text: str) -> list | None:
    """从模型输出中稳健解析 JSON 数组，容忍 ```json 代码块与前后噪声。"""
    if not text:
        return None
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
        cleaned = cleaned.strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            return parsed
        if isinstance(parsed, dict):
            for key in ("characters", "scenes", "items", "results"):
                if isinstance(parsed.get(key), list):
                    return parsed[key]
    except (json.JSONDecodeError, ValueError):
        pass
    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start != -1 and end != -1 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
            return parsed if isinstance(parsed, list) else None
        except (json.JSONDecodeError, ValueError):
            return None
    return None
