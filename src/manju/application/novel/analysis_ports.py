"""小说分析应用层：分析器 Port + 本地 Fake 实现。

分析器按维度产出结构化 payload。真实实现将调用 LLM（infrastructure 层按 Port 注入），
本期用 FakeNovelAnalyzer 基于小说章节做规则化、贴合漫剧改编+市场话术的占位产出，
以打通端到端闭环与单测。
"""
from __future__ import annotations

from typing import Protocol

from manju.domain.novel import Novel
from manju.domain.novel_analysis import AnalysisDimension


class NovelAnalyzer(Protocol):
    """分析器 Port：针对单个维度产出结构化结果 payload。"""

    def analyze_dimension(self, novel: Novel, dimension: AnalysisDimension) -> dict:
        ...


class FakeNovelAnalyzer:
    """本地 Fake 分析器：基于章节做确定性、结构化的占位分析。

    不接真实模型，但产出字段贴合「资深短剧/漫剧改编策划 + 市场」视角，
    用于打通前后端闭环、演示报告结构与编写单测。
    """

    def analyze_dimension(self, novel: Novel, dimension: AnalysisDimension) -> dict:
        handler = getattr(self, f"_{dimension.value}", None)
        if handler is None:  # pragma: no cover - 维度齐全时不会触发
            return {"summary": "（暂无该维度分析）"}
        return handler(novel)

    # -- 各维度 ------------------------------------------------------------
    def _genre_positioning(self, novel: Novel) -> dict:
        return {
            "summary": f"《{novel.title}》定位为强情节短剧，适配竖屏漫剧改编。",
            "primary_genre": "都市/逆袭",
            "sub_genres": ["悬疑", "情感"],
            "tags": ["爽感", "反转", "强冲突"],
            "audience": "18-35 岁泛娱乐用户，女性向偏多",
        }

    def _market_selling(self, novel: Novel) -> dict:
        return {
            "summary": "前 3 集需密集铺设钩子，单集至少 1 个爽点。",
            "hook_density": "高",
            "emotion_curve": ["压抑", "反击", "高潮", "悬念"],
            "selling_points": ["开场打脸", "身份反转", "情感拉扯"],
            "benchmark_hits": ["《XX逆袭》", "《YY重生》"],
        }

    def _characters(self, novel: Novel) -> dict:
        return {
            "summary": "建议聚焦主角成长弧线，配角服务于冲突。",
            "characters": [
                {
                    "name": "主角",
                    "role": "protagonist",
                    "tags": ["隐忍", "成长", "逆袭"],
                    "arc": "从弱势到掌控全局",
                },
                {
                    "name": "对手",
                    "role": "antagonist",
                    "tags": ["压迫", "傲慢"],
                    "arc": "从碾压到崩塌",
                },
            ],
            "relationship_notes": "主角与对手的权力反转是核心看点。",
        }

    def _worldview(self, novel: Novel) -> dict:
        return {
            "summary": "现代都市背景，规则清晰，无需重设定。",
            "era": "当代都市",
            "space": ["职场", "都市街区"],
            "golden_finger": "信息差 / 先知优势",
            "glossary": [],
        }

    def _plot_structure(self, novel: Novel) -> dict:
        return {
            "summary": "三幕式主线，支线服务于主线情绪。",
            "main_line": "主角逆境翻盘",
            "sub_lines": ["情感线", "复仇线"],
            "acts": ["铺垫与压抑", "反击与升级", "高潮与收束"],
            "climax_points": ["身份揭露", "终极对决"],
            "suspense_rhythm": "每集结尾留钩子",
        }

    def _episode_adaptation(self, novel: Novel) -> dict:
        # ⑥ 改编分集建议：按章节数估算分集，给出取材章节范围与单集钩子。
        total = max(novel.chapter_count, 1)
        suggested = min(max(total // 3, 1), 12)
        per = max(total // suggested, 1)
        episodes = []
        for i in range(suggested):
            start = i * per + 1
            end = total if i == suggested - 1 else (i + 1) * per
            episodes.append(
                {
                    "episode_number": i + 1,
                    "title": f"第{i + 1}集",
                    "source_chapter_range": [start, end],
                    "hook": "集尾反转留悬念",
                }
            )
        return {
            "summary": f"建议拆分为 {suggested} 集，每集取材约 {per} 章。",
            "suggested_episode_count": suggested,
            "episodes": episodes,
        }

    def _visual_style(self, novel: Novel) -> dict:
        return {
            "summary": "建议高对比都市冷色调，强调人物特写与情绪镜头。",
            "art_style": "写实都市漫画风",
            "color_tone": "冷色高对比",
            "camera_mood": "特写 + 快切",
            "key_scenes": ["雨夜对峙", "高位反击"],
        }

    def _adaptation_risk(self, novel: Novel) -> dict:
        return {
            "summary": "注意中段节奏拖沓与潜在敏感情节。",
            "pacing_risks": ["中段铺垫过长建议压缩"],
            "compliance_risks": ["涉及暴力情节需弱化处理"],
            "cut_suggestions": ["删减与主线无关的支线细节"],
        }

    def _commercial(self, novel: Novel) -> dict:
        return {
            "summary": "题材契合短剧付费模型，建议第 5-6 集设付费点。",
            "platform_fit": {"douyin": "高", "kuaishou": "中"},
            "completion_estimate": "前 3 集留存预估 60%+",
            "paywall_suggestions": ["第 6 集高潮前设付费卡点"],
        }
