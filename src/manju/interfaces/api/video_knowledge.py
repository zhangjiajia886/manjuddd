"""视频知识库 HTTP 端点（§18.2）：视频上传入库、审核、镜头片段检索、阶段视频参考注入。

入库链路：上传视频（base64）→ 抽帧 → 字幕识别 → 按字幕切镜头片段（落帧 + 时间码）→
片段嵌入 → 写向量索引，产出 DRAFT 资产，经 /approve 审定后方可被 approved_only 检索命中。
视频参考注入仅允许 storyboard / video_generate / compose 三个阶段。视频字节通过 base64 传输。
"""
import base64

from fastapi import APIRouter, Depends, HTTPException, status

from manju.domain.video_knowledge import (
    VideoAsset,
    VideoCitation,
    VideoTag,
    VideoType,
)
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    IngestVideoRequest,
    ReferenceVideoContextResponse,
    ReferenceVideoRequest,
    VideoAssetResponse,
    VideoCitationResponse,
    VideoSegmentResponse,
    VideoSegmentSearchRequest,
)

router = APIRouter(tags=["video-knowledge"])


def _present_asset(asset: VideoAsset) -> VideoAssetResponse:
    return VideoAssetResponse(
        id=asset.id, title=asset.title, video_type=str(asset.video_type), uri=asset.uri,
        duration_ms=asset.duration_ms, status=str(asset.status),
        tags=[t.name for t in asset.tags],
        segments=[
            VideoSegmentResponse(
                id=s.id, index=s.index, start_ms=s.start_ms, end_ms=s.end_ms,
                subtitle=s.subtitle, frame_count=len(s.frames),
                has_embedding=s.embedding is not None,
            )
            for s in asset.segments
        ],
    )


def _present_citation(c: VideoCitation) -> VideoCitationResponse:
    return VideoCitationResponse(
        asset_id=c.asset_id, segment_id=c.segment_id, uri=c.uri,
        start_ms=c.start_ms, end_ms=c.end_ms, subtitle=c.subtitle, score=c.score,
    )


def _decode(content_base64: str) -> bytes:
    try:
        return base64.b64decode(content_base64, validate=True)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail="invalid base64 content") from exc


def _require_asset(container: Container, asset_id: str) -> VideoAsset:
    asset = container.video_assets.get(asset_id)
    if asset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="video asset not found"
        )
    return asset


@router.post(
    "/video-assets", response_model=VideoAssetResponse,
    status_code=status.HTTP_201_CREATED,
)
def ingest_video(
    payload: IngestVideoRequest, container: Container = Depends(get_container)
) -> VideoAssetResponse:
    raw = _decode(payload.content_base64)
    tags = tuple(VideoTag(name=t) for t in payload.tags)
    try:
        asset = container.video_ingestion_service.ingest(
            title=payload.title, video_type=VideoType(payload.video_type), uri=payload.uri,
            raw=raw, duration_ms=payload.duration_ms,
            frame_interval_ms=payload.frame_interval_ms, tags=tags,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    container.video_assets[asset.id] = asset
    return _present_asset(asset)


@router.post("/video-assets/{asset_id}/approve", response_model=VideoAssetResponse)
def approve_video(
    asset_id: str, container: Container = Depends(get_container)
) -> VideoAssetResponse:
    asset = _require_asset(container, asset_id)
    try:
        asset.submit_for_review()
        asset.approve()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _present_asset(asset)


@router.post("/video-segment-search", response_model=list[VideoCitationResponse])
def search_video_segments(
    payload: VideoSegmentSearchRequest, container: Container = Depends(get_container)
) -> list[VideoCitationResponse]:
    citations = container.video_retrieval_service.search_segments(
        query=payload.query, assets=list(container.video_assets.values()),
        top_k=payload.top_k,
        required_tags={t.lower() for t in payload.required_tags},
        approved_only=payload.approved_only,
    )
    return [_present_citation(c) for c in citations]


@router.post("/video-references", response_model=ReferenceVideoContextResponse)
def build_video_reference_context(
    payload: ReferenceVideoRequest, container: Container = Depends(get_container)
) -> ReferenceVideoContextResponse:
    try:
        ctx = container.reference_video_injector.build_reference_context(
            stage_name=payload.stage_name, query=payload.query,
            assets=list(container.video_assets.values()), top_k=payload.top_k,
            required_tags={t.lower() for t in payload.required_tags} or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ReferenceVideoContextResponse(
        stage_name=ctx.stage_name, query=ctx.query,
        references=[_present_citation(c) for c in ctx.references],
    )
