import pytest

from manju.domain.quality import (
    MetricScore,
    QualityMetric,
    QualityReview,
    ReviewSource,
)


def test_metric_score_range_validation() -> None:
    with pytest.raises(ValueError, match="between 0.0 and 1.0"):
        MetricScore(metric=QualityMetric.FACE_QUALITY, score=1.5)


def test_quality_review_requires_artifact_id() -> None:
    with pytest.raises(ValueError, match="artifact_id is required"):
        QualityReview.create(artifact_id="", source=ReviewSource.AUTO_SCORE)


def test_quality_review_score_lookup() -> None:
    review = QualityReview.create(
        artifact_id="art-1",
        source=ReviewSource.DIRECTOR_SCORE,
        reviewer_id="director-1",
        metric_scores=[
            MetricScore(metric=QualityMetric.CHARACTER_CONSISTENCY, score=0.82),
            MetricScore(metric=QualityMetric.FACE_QUALITY, score=0.78),
        ],
    )

    assert review.score_of(QualityMetric.CHARACTER_CONSISTENCY) == 0.82
    assert review.score_of(QualityMetric.MOTION_STABILITY) is None


def test_evaluate_gate_passes_when_all_thresholds_met() -> None:
    review = QualityReview.create(
        artifact_id="art-1",
        source=ReviewSource.AUTO_SCORE,
        metric_scores=[
            MetricScore(metric=QualityMetric.CHARACTER_CONSISTENCY, score=0.82),
            MetricScore(metric=QualityMetric.FACE_QUALITY, score=0.78),
        ],
    )

    passed = review.evaluate_gate(
        {
            QualityMetric.CHARACTER_CONSISTENCY: 0.8,
            QualityMetric.FACE_QUALITY: 0.75,
        }
    )

    assert passed is True
    assert review.passed is True


def test_evaluate_gate_fails_on_missing_metric() -> None:
    review = QualityReview.create(
        artifact_id="art-1",
        source=ReviewSource.AUTO_SCORE,
        metric_scores=[
            MetricScore(metric=QualityMetric.CHARACTER_CONSISTENCY, score=0.82),
        ],
    )

    passed = review.evaluate_gate(
        {
            QualityMetric.CHARACTER_CONSISTENCY: 0.8,
            QualityMetric.FACE_QUALITY: 0.75,
        }
    )

    assert passed is False
    assert review.passed is False
