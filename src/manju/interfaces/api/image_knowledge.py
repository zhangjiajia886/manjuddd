"""图片知识库 HTTP 端点（§18.1）：图片上传入库、审核、以图搜图、失败图复盘、参考图注入。

入库链路：上传图片（base64）→ OCR → 标签 → 图像嵌入 → 写向量索引，产出 DRAFT 资产，
经 /approve 审定后方可被 approved_only 检索命中。以图搜图与参考图注入默认排除失败图复盘
集合，实现反面规避。图片字节通过 base64 传输，接口层解码后交由应用服务处理。
"""
import base64

from fastapi import APIRouter, Depends, HTTPException, status

from manju.domain.image_knowledge import (
    FailureCaseImage,
    ImageAsset,
    ImageCitation,
    ImageTag,
    ImageType,
)
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    FailureCaseImageResponse,
    ImageAssetResponse,
    ImageCitationResponse,
    ImageSearchRequest,
    IngestImageRequest,
    RecordFailureImageRequest,
    ReferenceImageContextResponse,
    ReferenceImageRequest,
)

router = APIRouter(tags=["image-knowledge"])


def _present_asset(asset: ImageAsset) -> ImageAssetResponse:
    return ImageAssetResponse(
        id=asset.id, title=asset.title, image_type=str(asset.image_type), uri=asset.uri,
        status=str(asset.status), ocr_text=asset.ocr_text,
        tags=[t.name for t in asset.tags], has_embedding=asset.embedding is not None,
    )


def _present_citation(c: ImageCitation) -> ImageCitationResponse:
    return ImageCitationResponse(asset_id=c.asset_id, uri=c.uri, title=c.title, score=c.score)


def _decode(content_base64: str) -> bytes:
    try:
        return base64.b64decode(content_base64, validate=True)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail="invalid base64 content") from exc


def _require_asset(container: Container, asset_id: str) -> ImageAsset:
    asset = container.image_assets.get(asset_id)
    if asset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="image asset not found"
        )
    return asset


@router.post(
    "/image-assets", response_model=ImageAssetResponse,
    status_code=status.HTTP_201_CREATED,
)
def ingest_image(
    payload: IngestImageRequest, container: Container = Depends(get_container)
) -> ImageAssetResponse:
    raw = _decode(payload.content_base64)
    tags = tuple(ImageTag(name=t) for t in payload.tags)
    asset = container.image_ingestion_service.ingest(
        title=payload.title, image_type=ImageType(payload.image_type), uri=payload.uri,
        raw=raw, tags=tags, run_ocr=payload.run_ocr,
        width=payload.width, height=payload.height,
    )
    container.image_assets[asset.id] = asset
    return _present_asset(asset)


@router.post("/image-assets/{asset_id}/approve", response_model=ImageAssetResponse)
def approve_image(
    asset_id: str, container: Container = Depends(get_container)
) -> ImageAssetResponse:
    asset = _require_asset(container, asset_id)
    try:
        asset.submit_for_review()
        asset.approve()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _present_asset(asset)


@router.post("/image-search", response_model=list[ImageCitationResponse])
def search_images(
    payload: ImageSearchRequest, container: Container = Depends(get_container)
) -> list[ImageCitationResponse]:
    raw = _decode(payload.content_base64)
    exclude = (
        {fc.asset_id for fc in container.failure_case_images.values()}
        if payload.exclude_failure_cases
        else set()
    )
    citations = container.image_retrieval_service.search_by_image(
        raw=raw, assets=list(container.image_assets.values()),
        ocr_text=payload.ocr_text, top_k=payload.top_k,
        required_tags={t.lower() for t in payload.required_tags},
        approved_only=payload.approved_only, exclude_asset_ids=exclude,
    )
    return [_present_citation(c) for c in citations]


@router.post(
    "/failure-case-images", response_model=FailureCaseImageResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_failure_image(
    payload: RecordFailureImageRequest, container: Container = Depends(get_container)
) -> FailureCaseImageResponse:
    _require_asset(container, payload.asset_id)
    fc = FailureCaseImage.record(
        asset_id=payload.asset_id, reason=payload.reason,
        stage_run_id=payload.stage_run_id, shot_id=payload.shot_id,
        tags=tuple(ImageTag(name=t) for t in payload.tags),
    )
    container.failure_case_images[fc.id] = fc
    return FailureCaseImageResponse(
        id=fc.id, asset_id=fc.asset_id, reason=fc.reason,
        stage_run_id=fc.stage_run_id, shot_id=fc.shot_id,
        tags=[t.name for t in fc.tags],
    )


@router.post("/image-references", response_model=ReferenceImageContextResponse)
def build_reference_context(
    payload: ReferenceImageRequest, container: Container = Depends(get_container)
) -> ReferenceImageContextResponse:
    raw = _decode(payload.content_base64)
    failures = (
        list(container.failure_case_images.values())
        if payload.exclude_failure_cases
        else None
    )
    ctx = container.reference_image_injector.build_reference_context(
        shot_id=payload.shot_id, query_image=raw,
        assets=list(container.image_assets.values()), ocr_text=payload.ocr_text,
        top_k=payload.top_k,
        required_tags={t.lower() for t in payload.required_tags} or None,
        failure_cases=failures,
    )
    return ReferenceImageContextResponse(
        stage_name=ctx.stage_name, shot_id=ctx.shot_id,
        references=[_present_citation(c) for c in ctx.references],
    )
