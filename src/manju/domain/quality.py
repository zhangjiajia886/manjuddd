"""质量评测领域模型。

承载对 Artifact 的质量评分与审核意见，对应实施计划第 32 节质量评分体系。

设计要点：
- QualityMetric 枚举对应各质量维度。
- QualityReview 记录单次评分事实，可追溯评分来源与评分人。
- 本模块不依赖框架、ORM 或模型 SDK。
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class QualityMetric(StrEnum):
    """质量维度枚举（实施计划 32.1）。"""

    CHARACTER_CONSISTENCY = "character_consistency"
    STYLE_CONSISTENCY = "style_consistency"
    COMPOSITION_QUALITY = "composition_quality"
    MOTION_STABILITY = "motion_stability"
    FACE_QUALITY = "face_quality"
    HAND_QUALITY = "hand_quality"
    TEXT_ARTIFACT = "text_artifact"
    STORY_RELEVANCE = "story_relevance"
    EMOTION_ACCURACY = "emotion_accuracy"
    AUDIO_NATURALNESS = "audio_naturalness"
    PLATFORM_FIT = "platform_fit"


class ReviewSource(StrEnum):
    """评分来源（实施计划 32.2）。"""

    AUTO_SCORE = "auto_score"
    REVIEWER_SCORE = "reviewer_score"
    DIRECTOR_SCORE = "director_score"
    AUDIENCE_PROXY_SCORE = "audience_proxy_score"


@dataclass(frozen=True)
class MetricScore:
    """单个质量维度的评分。分值约定为 0.0 - 1.0。"""

    metric: QualityMetric
    score: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.score <= 1.0:
            raise ValueError("MetricScore.score must be between 0.0 and 1.0")


@dataclass
class QualityReview:
    """质量评测实体：对某个 Artifact 的一次评分。

    可追溯评分来源、评分人与各维度分值，支持质量门禁判定。
    """

    id: str
    artifact_id: str
    source: ReviewSource
    metric_scores: list[MetricScore] = field(default_factory=list)
    reviewer_id: str | None = None
    comment: str = ""
    passed: bool | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.artifact_id:
            raise ValueError("QualityReview.artifact_id is required")
        if self.created_at is None:
            self.created_at = datetime.now(UTC)

    @classmethod
    def create(
        cls,
        artifact_id: str,
        source: ReviewSource,
        metric_scores: list[MetricScore] | None = None,
        reviewer_id: str | None = None,
        comment: str = "",
    ) -> "QualityReview":
        return cls(
            id=str(uuid4()),
            artifact_id=artifact_id,
            source=source,
            metric_scores=metric_scores or [],
            reviewer_id=reviewer_id,
            comment=comment,
        )

    def score_of(self, metric: QualityMetric) -> float | None:
        for item in self.metric_scores:
            if item.metric == metric:
                return item.score
        return None

    def evaluate_gate(self, thresholds: dict[QualityMetric, float]) -> bool:
        """根据质量门禁阈值判定是否通过，并记录 passed 结果。

        缺失维度视为不通过，避免漏检。
        """
        for metric, minimum in thresholds.items():
            score = self.score_of(metric)
            if score is None or score < minimum:
                self.passed = False
                return False
        self.passed = True
        return True
