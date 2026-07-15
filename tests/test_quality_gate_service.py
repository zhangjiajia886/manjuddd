"""QualityGateService 单元测试。

覆盖：门禁通过（不产失败案例）、门禁未过（登记 DRAFT 图资产 + 失败复盘并给出扣分原因）、
缺失维度视为不通过、批量结果聚合。
"""
from manju.application.quality_gate_service import (
    DEFAULT_IMAGE_GATE_THRESHOLDS,
    QualityGateBatchResult,
    QualityGateService,
)
from manju.domain.artifact import Artifact, ArtifactType
from manju.domain.quality import MetricScore, QualityMetric


def _artifact(uri: str = "s3://img/1.png") -> Artifact:
    return Artifact.create(
        artifact_type=ArtifactType.IMAGE,
        uri=uri,
        owner_type="shot",
        owner_id="shot-1",
        created_by_step_run_id="sr-1",
    )


class _StubScorer:
    """按固定维度分打分的桩评分器，便于精确控制门禁走向。"""

    def __init__(self, scores: dict[QualityMetric, float]) -> None:
        self._scores = scores

    def score(self, artifact):  # noqa: ANN001, ARG002
        return [MetricScore(metric=m, score=s) for m, s in self._scores.items()]


def test_gate_pass_does_not_record_failure_case() -> None:
    scorer = _StubScorer({m: 0.9 for m in DEFAULT_IMAGE_GATE_THRESHOLDS})
    service = QualityGateService(scorer=scorer)

    result = service.evaluate_artifact(_artifact(), shot_id="shot-1", stage_run_id="sr-1")

    assert result.passed is True
    assert result.failed is False
    assert result.review.passed is True
    assert result.image_asset is None
    assert result.failure_case is None


def test_gate_fail_records_failure_case_with_reason() -> None:
    scores = {m: 0.9 for m in DEFAULT_IMAGE_GATE_THRESHOLDS}
    scores[QualityMetric.FACE_QUALITY] = 0.1  # 单一维度拉低即未过
    service = QualityGateService(scorer=_StubScorer(scores))

    result = service.evaluate_artifact(_artifact(), shot_id="shot-1", stage_run_id="sr-1")

    assert result.passed is False
    assert result.review.passed is False
    assert result.image_asset is not None
    assert result.failure_case is not None
    # 失败案例指向新登记的图资产，且原因含未达阈值的维度名。
    assert result.failure_case.asset_id == result.image_asset.id
    assert result.failure_case.shot_id == "shot-1"
    assert result.failure_case.stage_run_id == "sr-1"
    assert QualityMetric.FACE_QUALITY.value in result.failure_case.reason


def test_gate_missing_metric_is_treated_as_fail() -> None:
    # 只给一个维度，其余门禁维度缺失 → 未过。
    service = QualityGateService(
        scorer=_StubScorer({QualityMetric.FACE_QUALITY: 0.99})
    )

    result = service.evaluate_artifact(_artifact(), shot_id="shot-1")

    assert result.passed is False
    assert result.failure_case is not None
    assert "缺失" in result.failure_case.reason


def test_batch_result_partitions_pass_and_fail() -> None:
    batch = QualityGateBatchResult()
    service_pass = QualityGateService(
        scorer=_StubScorer({m: 0.9 for m in DEFAULT_IMAGE_GATE_THRESHOLDS})
    )
    bad = {m: 0.9 for m in DEFAULT_IMAGE_GATE_THRESHOLDS}
    bad[QualityMetric.COMPOSITION_QUALITY] = 0.0
    service_fail = QualityGateService(scorer=_StubScorer(bad))

    batch.results.append(service_pass.evaluate_artifact(_artifact("a.png")))
    batch.results.append(service_fail.evaluate_artifact(_artifact("b.png")))

    assert len(batch.passed) == 1
    assert len(batch.failed) == 1
