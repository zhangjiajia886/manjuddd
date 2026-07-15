"""小说分析领域模型（二期 M-A2）。

分析视角 = 资深短剧/漫剧改编策划 + 市场分析，产出可直接指导漫剧生产与投放的
结构化报告。分析是用户手动发起的独立动作，可按维度增量生成与重跑。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum


class AnalysisDimension(StrEnum):
    """9 个分析维度，贴合漫剧改编指导与市场评估。"""

    GENRE_POSITIONING = "genre_positioning"      # ① 题材定位
    MARKET_SELLING = "market_selling"            # ② 市场卖点
    CHARACTERS = "characters"                    # ③ 人物谱
    WORLDVIEW = "worldview"                       # ④ 世界观设定
    PLOT_STRUCTURE = "plot_structure"            # ⑤ 剧情结构
    EPISODE_ADAPTATION = "episode_adaptation"    # ⑥ 改编分集建议
    VISUAL_STYLE = "visual_style"                # ⑦ 视觉风格指导
    ADAPTATION_RISK = "adaptation_risk"          # ⑧ 改编风险
    COMMERCIAL = "commercial"                    # ⑨ 商业化评估

    @classmethod
    def all(cls) -> list["AnalysisDimension"]:
        return list(cls)


# 维度展示名（中文），供接口层与前端使用。
DIMENSION_LABELS: dict[AnalysisDimension, str] = {
    AnalysisDimension.GENRE_POSITIONING: "题材定位",
    AnalysisDimension.MARKET_SELLING: "市场卖点",
    AnalysisDimension.CHARACTERS: "人物谱",
    AnalysisDimension.WORLDVIEW: "世界观设定",
    AnalysisDimension.PLOT_STRUCTURE: "剧情结构",
    AnalysisDimension.EPISODE_ADAPTATION: "改编分集建议",
    AnalysisDimension.VISUAL_STYLE: "视觉风格指导",
    AnalysisDimension.ADAPTATION_RISK: "改编风险",
    AnalysisDimension.COMMERCIAL: "商业化评估",
}


class DimensionStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class DimensionResult:
    """单个维度的分析结果。payload 为结构化字典，由分析器按维度填充。"""

    dimension: AnalysisDimension
    status: DimensionStatus = DimensionStatus.PENDING
    payload: dict = field(default_factory=dict)
    error: str = ""
    generated_at: datetime | None = None

    def complete(self, payload: dict) -> None:
        self.payload = payload
        self.status = DimensionStatus.COMPLETED
        self.error = ""
        self.generated_at = datetime.now(UTC)

    def fail(self, error: str) -> None:
        self.status = DimensionStatus.FAILED
        self.error = error
        self.generated_at = datetime.now(UTC)


@dataclass
class NovelAnalysis:
    """一本小说的分析报告聚合：按维度持有结果，支持增量更新与重跑。"""

    novel_id: str
    dimensions: dict[AnalysisDimension, DimensionResult] = field(default_factory=dict)

    def upsert(self, result: DimensionResult) -> None:
        self.dimensions[result.dimension] = result

    def get(self, dimension: AnalysisDimension) -> DimensionResult | None:
        return self.dimensions.get(dimension)

    @property
    def completed_dimensions(self) -> list[AnalysisDimension]:
        return [
            dim
            for dim, result in self.dimensions.items()
            if result.status == DimensionStatus.COMPLETED
        ]

    @property
    def is_complete(self) -> bool:
        """所有 9 个维度均已完成视为整体完成。"""
        return all(
            self.dimensions.get(dim) is not None
            and self.dimensions[dim].status == DimensionStatus.COMPLETED
            for dim in AnalysisDimension.all()
        )

    def episode_suggestions(self) -> list[dict]:
        """从⑥改编分集建议维度取出分集列表，供项目剧集规划消费。"""
        result = self.dimensions.get(AnalysisDimension.EPISODE_ADAPTATION)
        if result is None or result.status != DimensionStatus.COMPLETED:
            return []
        episodes = result.payload.get("episodes", [])
        return episodes if isinstance(episodes, list) else []
