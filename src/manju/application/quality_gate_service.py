"""QualityGateService——产出后质量门禁的应用层用例。

对应 §13 质量门禁接入主链：任何镜头级产出（图片/视频）落库后，自动对其打分、
按维度阈值判定门禁；未过门禁的产出不进入下游，而是沉淀到失败案例库（FailureCaseImage），
形成「产出即评、未过即沉淀」的质量闭环，供以图搜图时反面规避。

设计要点：
- 评分经 GateQualityScorer Port（真实由打分模型适配，本地用确定性 Fake）。
- 门禁阈值为 dict[QualityMetric, float]，缺失维度视为不通过（quality.evaluate_gate 语义）。
- 未过门禁：为失败产出登记一条 DRAFT ImageAsset，再记 FailureCaseImage 指向它。
- 本服务不直接持久化，产出的实体由上层在 UnitOfWork/容器 store 内决定落库时机。
"""
from dataclasses import dataclass, field
from typing import Protocol

from manju.domain.artifact import Artifact
from manju.domain.image_knowledge import FailureCaseImage, ImageAsset, ImageTag, ImageType
from manju.domain.quality import MetricScore, QualityMetric, QualityReview, ReviewSource

# 图片产出的默认门禁阈值：覆盖角色一致性/画面质量/脸手质量等关键维度。
DEFAULT_IMAGE_GATE_THRESHOLDS: dict[QualityMetric, float] = {
    QualityMetric.CHARACTER_CONSISTENCY: 0.6,
    QualityMetric.COMPOSITION_QUALITY: 0.6,
    QualityMetric.FACE_QUALITY: 0.6,
}


class GateQualityScorer(Protocol):
    """门禁评分 Port：对产出 Artifact 产出各质量维度分值（0.0~1.0）。"""

    def score(self, artifact: Artifact) -> list[MetricScore]:
        ...


class FakeGateQualityScorer:
    """Fake 门禁评分器：用 artifact uri 的稳定哈希产出确定性维度分，便于本地与测试。"""

    def score(self, artifact: Artifact) -> list[MetricScore]:
        seed = abs(hash(artifact.uri))
        return [
            MetricScore(
                metric=metric,
                score=((seed >> (index * 3)) % 100) / 100.0,
            )
            for index, metric in enumerate(DEFAULT_IMAGE_GATE_THRESHOLDS)
        ]


@dataclass
class QualityGateResult:
    """单个产出的门禁判定结果。"""

    artifact_id: str
    shot_id: str | None
    passed: bool
    review: QualityReview
    image_asset: ImageAsset | None = None
    failure_case: FailureCaseImage | None = None

    @property
    def failed(self) -> bool:
        return not self.passed


@dataclass
class QualityGateBatchResult:
    """一批产出的门禁判定汇总。"""

    results: list[QualityGateResult] = field(default_factory=list)

    @property
    def passed(self) -> list[QualityGateResult]:
        return [r for r in self.results if r.passed]

    @property
    def failed(self) -> list[QualityGateResult]:
        return [r for r in self.results if r.failed]


class QualityGateService:
    """质量门禁服务：对产出打分、判定门禁，未过则沉淀失败案例。"""

    def __init__(
        self,
        scorer: GateQualityScorer | None = None,
        thresholds: dict[QualityMetric, float] | None = None,
    ) -> None:
        self._scorer = scorer or FakeGateQualityScorer()
        self._thresholds = thresholds or dict(DEFAULT_IMAGE_GATE_THRESHOLDS)

    def evaluate_artifact(
        self,
        artifact: Artifact,
        shot_id: str | None = None,
        stage_run_id: str | None = None,
    ) -> QualityGateResult:
        """对单个产出评分并判定门禁；未过则登记失败案例（DRAFT 图资产 + 失败复盘）。"""
        metric_scores = self._scorer.score(artifact)
        review = QualityReview.create(
            artifact_id=artifact.id,
            source=ReviewSource.AUTO_SCORE,
            metric_scores=metric_scores,
            comment="auto quality gate",
        )
        passed = review.evaluate_gate(self._thresholds)
        if passed:
            return QualityGateResult(
                artifact_id=artifact.id, shot_id=shot_id, passed=True, review=review
            )

        image_asset = ImageAsset.create(
            title=f"failed-{artifact.id}",
            image_type=ImageType.PNG,
            uri=artifact.uri,
        )
        failure_case = FailureCaseImage.record(
            asset_id=image_asset.id,
            reason=self._failure_reason(review),
            stage_run_id=stage_run_id,
            shot_id=shot_id,
            tags=(ImageTag(name="quality_gate_failed"),),
        )
        return QualityGateResult(
            artifact_id=artifact.id,
            shot_id=shot_id,
            passed=False,
            review=review,
            image_asset=image_asset,
            failure_case=failure_case,
        )

    def _failure_reason(self, review: QualityReview) -> str:
        """据未达阈值的维度组织失败原因，可溯源到具体扣分项。"""
        breaches: list[str] = []
        for metric, minimum in self._thresholds.items():
            score = review.score_of(metric)
            if score is None or score < minimum:
                shown = "缺失" if score is None else f"{score:.2f}"
                breaches.append(f"{metric.value}={shown}<{minimum:.2f}")
        return "质量门禁未通过: " + ", ".join(breaches)
