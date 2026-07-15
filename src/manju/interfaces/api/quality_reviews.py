"""质量评测相关 HTTP 端点：对 Artifact 提交一次质量评分。"""
from fastapi import APIRouter, Depends, HTTPException, status

from manju.domain.quality import (
    MetricScore,
    QualityMetric,
    QualityReview,
    ReviewSource,
)
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    CreateQualityReviewRequest,
    QualityReviewResponse,
)

router = APIRouter(tags=["quality-reviews"])


def _present(review: QualityReview) -> QualityReviewResponse:
    return QualityReviewResponse(
        id=review.id,
        artifact_id=review.artifact_id,
        source=str(review.source),
        reviewer_id=review.reviewer_id,
        comment=review.comment,
        metric_scores={str(item.metric): item.score for item in review.metric_scores},
    )


@router.post(
    "/quality-reviews", response_model=QualityReviewResponse, status_code=status.HTTP_201_CREATED
)
def create_quality_review(
    payload: CreateQualityReviewRequest,
    container: Container = Depends(get_container),
) -> QualityReviewResponse:
    if container.uow.artifacts.get(payload.artifact_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="artifact not found")

    try:
        source = ReviewSource(payload.source)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"unsupported source: {payload.source}",
        ) from exc

    try:
        metric_scores = [
            MetricScore(metric=QualityMetric(item.metric), score=item.score)
            for item in payload.metric_scores
        ]
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail=str(exc)
        ) from exc

    review = QualityReview.create(
        artifact_id=payload.artifact_id,
        source=source,
        metric_scores=metric_scores,
        reviewer_id=payload.reviewer_id,
        comment=payload.comment,
    )
    container.quality_reviews[review.id] = review
    return _present(review)
