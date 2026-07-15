"""从小说章节实时调 LLM 生成单集剧本的应用层生成器。

打通「小说 → 剧本」链路：以本集取材章节正文为素材，一次性产出结构化剧本
（创意意图 + 戏剧结构 + 节拍与台词），并组装为 EpisodeScript 领域对象返回。

约束：
- 仅依赖 application 层 ModelGateway Port，不感知具体供应商（infrastructure 注入）。
- 模型必须返回单个 JSON 对象；解析失败抛 ValueError，由接口层转 4xx/5xx。
- 领域不变量（意图必填卖点、结构节拍连续）由 EpisodeScript/值对象在组装时强校验。
"""
from __future__ import annotations

import json

from manju.application.model_governance.gateways import GatewayRequest, ModelGateway
from manju.domain.story import (
    Beat,
    CreativeIntent,
    DialogueLine,
    DramaticStructure,
    EpisodeScript,
    StructureBeat,
)
from uuid import uuid4

CALL_POINT_ID = "episode_script.from_novel"

_SYSTEM_PROMPT = (
    "你是资深竖屏漫剧（漫画分镜短剧）编剧。你需要基于给定的小说章节正文，"
    "为指定的一集创作可直接投入分镜的结构化剧本：明确创意意图、戏剧结构与逐拍台词。"
    "请严格依据章节真实情节创作，不要编造原文不存在的人物或事件，输出精炼、贴合竖屏节奏。"
)


class ScriptGenerator:
    """从小说章节生成单集剧本：一次 LLM 调用产出结构化剧本 JSON 并组装领域对象。"""

    def __init__(
        self,
        gateway: ModelGateway,
        provider_id: str,
        model_id: str,
        temperature: float = 0.7,
        max_chapter_chars: int = 4000,
    ) -> None:
        if not model_id:
            raise ValueError("ScriptGenerator requires a model_id")
        self._gateway = gateway
        self._provider_id = provider_id
        self._model_id = model_id
        self._temperature = temperature
        self._max_chapter_chars = max_chapter_chars

    def generate(
        self,
        episode_id: str,
        project_title: str,
        genre: str,
        platform: str,
        episode_number: int,
        episode_title: str,
        synopsis: str,
        chapter_text: str,
    ) -> EpisodeScript:
        """调 LLM 生成剧本 JSON 并组装为 EpisodeScript（version 由领域默认 draft）。"""
        prompt = self._build_prompt(
            project_title=project_title,
            genre=genre,
            episode_number=episode_number,
            episode_title=episode_title,
            synopsis=synopsis,
            chapter_text=chapter_text,
        )
        request = GatewayRequest(
            call_point_id=CALL_POINT_ID,
            provider_id=self._provider_id,
            model_id=self._model_id,
            payload={
                "messages": [
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                "temperature": self._temperature,
            },
        )
        response = self._gateway.invoke(request)
        text = str(response.output.get("text", "")) if response.output else ""
        data = _parse_json_object(text)
        if data is None:
            raise ValueError("模型未返回可解析的剧本 JSON 对象")
        return self._assemble(episode_id, genre, platform, data)

    def _assemble(
        self,
        episode_id: str,
        genre_fallback: str,
        platform_fallback: str,
        data: dict,
    ) -> EpisodeScript:
        intent_d = data.get("creative_intent", {}) or {}
        selling_points = tuple(
            str(s).strip()
            for s in (intent_d.get("selling_points") or [])
            if str(s).strip()
        )
        if not selling_points:
            selling_points = ("原著高光改编",)
        intent = CreativeIntent(
            genre=str(intent_d.get("genre", "") or genre_fallback) or "剧情",
            selling_points=selling_points,
            target_audience=str(intent_d.get("target_audience", "")),
            tone=str(intent_d.get("tone", "")),
            platform=str(intent_d.get("platform", "") or platform_fallback),
        )

        structure_d = data.get("structure", {}) or {}
        structure_beats_raw = structure_d.get("beats") or []
        structure_beats = tuple(
            StructureBeat(
                index=i,
                name=str(b.get("name", f"节拍{i}")).strip() or f"节拍{i}",
                purpose=str(b.get("purpose", "")).strip(),
                emotion=str(b.get("emotion", "")).strip(),
            )
            for i, b in enumerate(
                (b for b in structure_beats_raw if isinstance(b, dict)), start=1
            )
        )
        if not structure_beats:
            structure_beats = (
                StructureBeat(index=1, name="开场钩子", purpose="建立悬念", emotion="紧张"),
            )
        structure = DramaticStructure(
            beats=structure_beats,
            hook=str(structure_d.get("hook", "")).strip(),
        )

        beats: list[Beat] = []
        for i, b in enumerate(
            (b for b in (data.get("beats") or []) if isinstance(b, dict)), start=1
        ):
            dialogue_lines = [
                DialogueLine(
                    character=str(d.get("character", "")).strip(),
                    text=str(d.get("text", "")).strip(),
                    emotion=str(d.get("emotion", "")).strip(),
                )
                for d in (b.get("dialogue_lines") or [])
                if isinstance(d, dict) and str(d.get("text", "")).strip()
            ]
            beats.append(
                Beat(
                    id=str(uuid4()),
                    index=i,
                    summary=str(b.get("summary", "")).strip() or f"第{i}拍",
                    emotion_in=str(b.get("emotion_in", "")).strip(),
                    emotion_out=str(b.get("emotion_out", "")).strip(),
                    dialogue_lines=dialogue_lines,
                )
            )

        return EpisodeScript(
            id=str(uuid4()),
            episode_id=episode_id,
            creative_intent=intent,
            structure=structure,
            beats=beats,
        )

    def _build_prompt(
        self,
        project_title: str,
        genre: str,
        episode_number: int,
        episode_title: str,
        synopsis: str,
        chapter_text: str,
    ) -> str:
        chapters = chapter_text[: self._max_chapter_chars] or "（无正文）"
        return (
            f"项目：《{project_title}》（{genre}）\n"
            f"本集：第{episode_number}集《{episode_title}》\n"
            f"本集梗概/钩子：{synopsis or '（无）'}\n"
            f"取材章节正文（节选）：\n{chapters}\n\n"
            "请基于以上内容创作本集剧本，"
            "只输出一个 JSON 对象，不要包含任何解释或 Markdown 代码块标记，结构如下：\n"
            "{\n"
            '  "creative_intent": {\n'
            '    "genre": "题材",\n'
            '    "selling_points": ["卖点1", "卖点2"],\n'
            '    "target_audience": "目标受众",\n'
            '    "tone": "整体基调",\n'
            '    "platform": "投放平台"\n'
            "  },\n"
            '  "structure": {\n'
            '    "hook": "开场钩子一句话",\n'
            '    "beats": [\n'
            '      {"name": "节拍名", "purpose": "叙事作用", "emotion": "情绪"}\n'
            "    ]\n"
            "  },\n"
            '  "beats": [\n'
            "    {\n"
            '      "summary": "本拍剧情概述",\n'
            '      "emotion_in": "入情绪",\n'
            '      "emotion_out": "出情绪",\n'
            '      "dialogue_lines": [\n'
            '        {"character": "角色名", "text": "台词", "emotion": "情绪"}\n'
            "      ]\n"
            "    }\n"
            "  ]\n"
            "}\n"
            "structure.beats 建议按「开场钩子/铺垫/冲突升级/高潮/集尾悬念」组织；"
            "beats 为逐拍台词，角色名需与原著一致。"
        )


def _parse_json_object(text: str) -> dict | None:
    """从模型输出中稳健解析单个 JSON 对象，容忍 ```json 代码块与前后噪声。"""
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
        if isinstance(parsed, dict):
            return parsed
    except (json.JSONDecodeError, ValueError):
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
            return parsed if isinstance(parsed, dict) else None
        except (json.JSONDecodeError, ValueError):
            return None
    return None
