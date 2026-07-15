"""Artifact 相关 HTTP 端点：锁定 / 版本化替换 / 重跑。"""
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from manju.application.artifact_service import ArtifactNotFoundError, ArtifactService
from manju.application.composition.media_store import MEDIA_URI_SCHEME
from manju.application.progress_events import ProgressEventType
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import ArtifactResponse, ComposeArtifactDetailResponse

router = APIRouter(tags=["artifacts"])


def _present_artifact(artifact) -> ArtifactResponse:
    return ArtifactResponse(
        id=artifact.id,
        artifact_type=str(artifact.artifact_type),
        status=str(artifact.status),
        uri=artifact.uri,
    )


def _present_compose_artifact(artifact) -> dict[str, object]:
    playable = artifact.uri.startswith(f"{MEDIA_URI_SCHEME}://")
    return {
        "id": artifact.id,
        "artifact_type": str(artifact.artifact_type),
        "status": str(artifact.status),
        "uri": artifact.uri,
        "novel_id": artifact.novel_id,
        "compose_job_id": artifact.compose_job_id,
        "compose_step": artifact.compose_step,
        "shot_id": artifact.shot_id,
        "revision": artifact.revision,
        "created_at": artifact.created_at.isoformat() if artifact.created_at else None,
        "content_type": artifact.media_content_type,
        "duration_sec": artifact.media_duration_sec,
        "byte_size": artifact.media_byte_size,
        "playable": playable,
        "content_url": f"/artifacts/{artifact.id}/content" if playable else None,
    }


def _present_compose_artifact_detail(artifact) -> ComposeArtifactDetailResponse:
    return ComposeArtifactDetailResponse(
        **_present_compose_artifact(artifact),
        editable_payload=artifact.editable_payload,
    )


@router.get("/artifacts/{artifact_id}", response_model=ArtifactResponse)
def get_artifact(
    artifact_id: str, container: Container = Depends(get_container)
) -> ArtifactResponse:
    artifact = container.uow.artifacts.get(artifact_id)
    if artifact is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="artifact not found"
        )
    return _present_artifact(artifact)


@router.post("/artifacts/{artifact_id}/lock", response_model=ArtifactResponse)
def lock_artifact(
    artifact_id: str, container: Container = Depends(get_container)
) -> ArtifactResponse:
    service = ArtifactService(container.uow)
    try:
        artifact = service.lock_artifact(artifact_id)
    except ArtifactNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if artifact.owner_type == "shot":
        container.progress_broker.publish_event(
            workflow_run_id=artifact.owner_id,
            event_type=ProgressEventType.ARTIFACT_LOCKED,
            payload={"artifact_id": artifact.id, "uri": artifact.uri},
        )
    return _present_artifact(artifact)


def _publish_generated_event(container: Container, artifact) -> None:
    container.progress_broker.publish_event(
        workflow_run_id=artifact.owner_id,
        event_type=ProgressEventType.ARTIFACT_GENERATED,
        payload={
            "artifact_id": artifact.id,
            "compose_job_id": artifact.compose_job_id,
            "compose_step": artifact.compose_step,
            "revision": artifact.revision,
            "uri": artifact.uri,
        },
    )


@router.post(
    "/artifacts/{artifact_id}/replace",
    response_model=ComposeArtifactDetailResponse,
)
async def replace_artifact(
    artifact_id: str,
    file: UploadFile = File(...),
    container: Container = Depends(get_container),
) -> ComposeArtifactDetailResponse:
    service = ArtifactService(
        container.uow,
        media_store=container.media_store,
        media_gateway=container._build_media_gateway(),
        compose_jobs=container.compose_jobs,
    )
    try:
        data = await file.read()
        artifact = service.replace_compose_artifact(
            artifact_id,
            data=data,
            content_type=file.content_type or "application/octet-stream",
        )
    except ArtifactNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if artifact.compose_step == "compose" and artifact.compose_job_id:
        job = service.get_compose_job(artifact.compose_job_id)
        if job is not None and job.final_video is not None:
            container.final_videos[job.final_video.id] = job.final_video
    _publish_generated_event(container, artifact)
    return _present_compose_artifact_detail(artifact)


@router.post(
    "/artifacts/{artifact_id}/rerun",
    response_model=ComposeArtifactDetailResponse,
)
def rerun_artifact(
    artifact_id: str,
    container: Container = Depends(get_container),
) -> ComposeArtifactDetailResponse:
    service = ArtifactService(
        container.uow,
        media_store=container.media_store,
        media_gateway=container._build_media_gateway(),
        compose_jobs=container.compose_jobs,
    )
    try:
        artifact = service.rerun_compose_artifact(artifact_id)
    except ArtifactNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if artifact.compose_step == "compose" and artifact.compose_job_id:
        job = service.get_compose_job(artifact.compose_job_id)
        if job is not None and job.final_video is not None:
            container.final_videos[job.final_video.id] = job.final_video
    _publish_generated_event(container, artifact)
    return _present_compose_artifact_detail(artifact)
