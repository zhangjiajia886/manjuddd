"""基于真实大模型的小说分析器（二期 M-A2 真实化）。

实现 NovelAnalyzer Port：按维度构造「资深短剧/漫剧改编策划 + 市场分析」提示词，
经 ModelGateway 调用真实 LLM，解析模型返回的结构化 JSON 作为该维度 payload。

约束：
- 仅依赖 application 层的 ModelGateway Port，不感知具体供应商（infrastructure 注入）。
- 单维度调用失败/解析失败由上层 NovelAnalysisService 记为该维度失败，不影响其它维度。
"""
from __future__ import annotations

import json

from manju.application.model_governance.gateways import GatewayRequest, ModelGateway
from manju.domain.novel import Novel
from manju.domain.novel_analysis import AnalysisDimension

CALL_POINT_ID = "novel_analysis"

_SYSTEM_PROMPT = (
    "你是资深短剧/漫剧改编策划兼市场分析专家，服务于竖屏漫剧（漫画分镜短剧）的"
    "选材、改编与商业化。你的判断需贴合真实市场：爽点密度、钩子节奏、付费卡点、"
    "平台适配与合规风险。请严格依据提供的小说内容作答，不要编造原文没有的设定。"
)

# 各维度的产出契约（JSON 骨架）。模型必须只输出符合骨架的 JSON。
_DIMENSION_SPECS: dict[AnalysisDimension, dict[str, str]] = {
    AnalysisDimension.GENRE_POSITIONING: {
        "task": "判定题材定位：主类型/子类型、题材标签、目标受众画像。",
        "schema": (
            '{"summary": "一句话定位", "primary_genre": "主类型", '
            '"sub_genres": ["子类型"], "tags": ["题材标签"], "audience": "受众画像"}'
        ),
    },
    AnalysisDimension.MARKET_SELLING: {
        "task": "提炼市场卖点：爽点密度、情绪曲线、核心卖点、可对标的爆款类型。",
        "schema": (
            '{"summary": "卖点总览", "hook_density": "高/中/低", '
            '"emotion_curve": ["情绪节点"], "selling_points": ["卖点"], '
            '"benchmark_hits": ["对标作品/类型"]}'
        ),
    },
    AnalysisDimension.CHARACTERS: {
        "task": "梳理人物谱：主配角、人设标签、关系与成长弧线。",
        "schema": (
            '{"summary": "人物总览", "characters": [{"name": "角色名", '
            '"role": "protagonist/antagonist/supporting", "tags": ["人设标签"], '
            '"arc": "成长弧线"}], "relationship_notes": "核心关系说明"}'
        ),
    },
    AnalysisDimension.WORLDVIEW: {
        "task": "概括世界观设定：时代/空间、金手指/规则、关键名词表。",
        "schema": (
            '{"summary": "设定总览", "era": "时代背景", "space": ["主要空间"], '
            '"golden_finger": "金手指/核心规则", "glossary": ["专有名词"]}'
        ),
    },
    AnalysisDimension.PLOT_STRUCTURE: {
        "task": "拆解剧情结构：主线/支线、分幕、高潮点与悬念节奏。",
        "schema": (
            '{"summary": "结构总览", "main_line": "主线", "sub_lines": ["支线"], '
            '"acts": ["分幕"], "climax_points": ["高潮点"], '
            '"suspense_rhythm": "悬念节奏说明"}'
        ),
    },
    AnalysisDimension.EPISODE_ADAPTATION: {
        "task": (
            "给出漫剧改编分集建议：基于总章节数划分集数，每集标注取材章节范围"
            "（闭区间，且必须落在 1 到总章节数之间、覆盖全书且不重叠）与单集钩子。"
        ),
        "schema": (
            '{"summary": "分集策略", "suggested_episode_count": 12, '
            '"episodes": [{"episode_number": 1, "title": "第1集标题", '
            '"source_chapter_range": [1, 8], "hook": "集尾钩子"}]}'
        ),
    },
    AnalysisDimension.VISUAL_STYLE: {
        "task": "给出视觉风格指导：画风、色调、镜头基调与关键场景。",
        "schema": (
            '{"summary": "视觉总览", "art_style": "画风", "color_tone": "色调", '
            '"camera_mood": "镜头基调", "key_scenes": ["关键场景"]}'
        ),
    },
    AnalysisDimension.ADAPTATION_RISK: {
        "task": "评估改编风险：节奏拖沓、敏感/合规风险与删改建议。",
        "schema": (
            '{"summary": "风险总览", "pacing_risks": ["节奏风险"], '
            '"compliance_risks": ["合规风险"], "cut_suggestions": ["删改建议"]}'
        ),
    },
    AnalysisDimension.COMMERCIAL: {
        "task": "做商业化评估：平台适配、完播预估与付费点位建议。",
        "schema": (
            '{"summary": "商业化总览", "platform_fit": {"douyin": "高/中/低", '
            '"kuaishou": "高/中/低"}, "completion_estimate": "完播预估", '
            '"paywall_suggestions": ["付费卡点建议"]}'
        ),
    },
}


class LLMNovelAnalyzer:
    """真实 LLM 小说分析器：经 ModelGateway 调用文本大模型并解析结构化 JSON。"""

    def __init__(
        self,
        gateway: ModelGateway,
        provider_id: str,
        model_id: str,
        max_content_chars: int = 8000,
        temperature: float = 0.4,
    ) -> None:
        if not model_id:
            raise ValueError("LLMNovelAnalyzer requires a model_id")
        self._gateway = gateway
        self._provider_id = provider_id
        self._model_id = model_id
        self._max_content_chars = max_content_chars
        self._temperature = temperature

    def analyze_dimension(self, novel: Novel, dimension: AnalysisDimension) -> dict:
        spec = _DIMENSION_SPECS[dimension]
        prompt = self._build_prompt(novel, spec)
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
        payload = _parse_json_object(text)
        if payload is None:
            raise ValueError("模型未返回可解析的 JSON 分析结果")
        return payload

    def _build_prompt(self, novel: Novel, spec: dict[str, str]) -> str:
        digest = self._build_digest(novel)
        return (
            f"{spec['task']}\n\n"
            f"【小说信息与节选】\n{digest}\n\n"
            f"【输出要求】只输出一个 JSON 对象，不要包含任何解释或 Markdown 代码块标记，"
            f"字段需与以下骨架一致（值替换为你的分析）：\n{spec['schema']}"
        )

    def _build_digest(self, novel: Novel) -> str:
        head = [
            f"书名：{novel.title}",
            f"作者：{novel.author or '佚名'}",
            f"总章节数：{novel.chapter_count}",
            f"总字数：{novel.word_count}",
        ]
        chapters = novel.chapters
        if not chapters:
            return "\n".join(head) + "\n\n章节节选：（暂无章节内容）"

        sample_count = min(len(chapters), 40)
        stride = max(1, len(chapters) // sample_count)
        per_chapter = max(120, self._max_content_chars // sample_count)
        used = 0
        snippets: list[str] = []
        for i in range(0, len(chapters), stride):
            chapter = chapters[i]
            text = chapter.content.strip().replace("\n", " ")
            snippet = text[:per_chapter]
            snippets.append(f"第{chapter.chapter_number}章《{chapter.title}》：{snippet}")
            used += len(snippet)
            if used >= self._max_content_chars:
                break
        return "\n".join(head) + "\n\n章节节选：\n" + "\n".join(snippets)


def _parse_json_object(text: str) -> dict | None:
    """从模型输出中稳健解析 JSON 对象，容忍 ```json 代码块与前后噪声。"""
    if not text:
        return None
    cleaned = text.strip()
    if cleaned.startswith("```"):
        # 去除 ```json ... ``` 围栏
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
        cleaned = cleaned.strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except (json.JSONDecodeError, ValueError):
        pass
    # 回退：截取首个 { 到最后一个 } 之间的子串再尝试解析
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
            return parsed if isinstance(parsed, dict) else None
        except (json.JSONDecodeError, ValueError):
            return None
    return None
