"""Shot 级单步重跑端点：对单个镜头的某一步（image / video）进行局部重跑。

POST /shots/{shot_id}/steps/{step_name}/rerun
- 按 shot_id 跨分镜定位 Shot；找不到返回 404。
- 已锁定 Shot 不被普通重跑覆盖，返回 skipped=True（领域不变量）。
- 当前支持 step_name=image（单镜出图）与 video（单镜出视频），其它步骤返回 422。
- 成功重跑产出新的 IMAGE/VIDEO Artifact 并持久化，同时发布 artifact.generated 进度事件。
"""
from fastapi import APIRouter, Depends, HTTPException, status

from manju.interfaces.api.container import Container, get_container
from manju.application.progress_events import ProgressEventType
from manju.interfaces.schemas.api_models import (
    SceneResponse,
    ShotRerunResponse,
    ShotResponse,
)

router = APIRouter(tags=["shots"])

_SUPPORTED_STEPS = {"image", "video"}


def _episode_to_project(container: Container) -> dict[str, str]:
    """构建 episode_id → project_id 映射：分镜挂在剧集下，剧集归属项目。

    内存态 UoW 无 episodes 仓储 list 能力时逐一 get；持久化态直接查询。
    映射用于把分镜聚合展开的场景/镜头归位到项目维度。
    """
    mapping: dict[str, str] = {}
    projects_repo = getattr(container.uow, "projects", None)
    if projects_repo is None:
        return mapping
    for project in projects_repo.list_all():
        for episode in project.episodes or []:
            mapping[episode.id] = project.id
    return mapping


@router.post(
    "/shots/{shot_id}/steps/{step_name}/rerun", response_model=ShotRerunResponse
)
def rerun_shot_step(
    shot_id: str,
    step_name: str,
    container: Container = Depends(get_container),
) -> ShotRerunResponse:
    if step_name not in _SUPPORTED_STEPS:
        raise HTTPException(status_code=422, detail=f"unsupported step: {step_name}")

    found = container.storyboards.find_by_shot(shot_id)
    if found is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="shot not found")
    storyboard, shot = found

    if step_name == "video":
        result = container.shot_video_service.rerun_shot(shot, stage_run_id=storyboard.id)
    else:
        result = container.shot_image_service.rerun_shot(shot, stage_run_id=storyboard.id)

    if result.skipped:
        return ShotRerunResponse(shot_id=shot_id, skipped=True, succeeded=False)

    if not result.succeeded:
        return ShotRerunResponse(
            shot_id=shot_id, skipped=False, succeeded=False,
            error_message=result.error_message,
        )

    with container.uow:
        if result.artifact is not None:
            container.uow.artifacts.add(result.artifact)
        container.storyboards.add(storyboard)
        container.uow.commit()

    artifact_id = result.artifact.id if result.artifact else None
    if step_name == "video":
        event_payload = {"shot_id": shot_id, "video_artifact_id": artifact_id}
        response = ShotRerunResponse(
            shot_id=shot_id, skipped=False, succeeded=True,
            video_artifact_id=artifact_id,
        )
    else:
        event_payload = {"shot_id": shot_id, "image_artifact_id": artifact_id}
        response = ShotRerunResponse(
            shot_id=shot_id, skipped=False, succeeded=True,
            image_artifact_id=artifact_id,
        )

    container.progress_broker.publish_event(
        workflow_run_id=shot_id,
        event_type=ProgressEventType.ARTIFACT_GENERATED,
        payload=event_payload,
    )
    return response


@router.get("/scenes", response_model=list[SceneResponse])
def list_scenes(
    project_id: str | None = None,
    container: Container = Depends(get_container),
) -> list[SceneResponse]:
    """场次只读列表：从所有分镜聚合展开场次，按项目归位，可选 project_id 过滤。"""
    storyboards_repo = getattr(container, "storyboards", None)
    if storyboards_repo is None:
        return []
    ep_to_proj = _episode_to_project(container)
    scenes: list[SceneResponse] = []
    for storyboard in storyboards_repo.list_all():
        proj_id = ep_to_proj.get(storyboard.episode_id, "")
        if project_id and proj_id != project_id:
            continue
        for scene in storyboard.scenes:
            scenes.append(
                SceneResponse(
                    id=scene.id,
                    project_id=proj_id,
                    episode_id=storyboard.episode_id,
                    storyboard_id=storyboard.id,
                    index=scene.index,
                    location=scene.location,
                    time_of_day=scene.time_of_day,
                    characters=list(scene.characters),
                    dramatic_goal=scene.dramatic_goal,
                )
            )
    return scenes


@router.get("/shots", response_model=list[ShotResponse])
def list_shots(
    project_id: str | None = None,
    container: Container = Depends(get_container),
) -> list[ShotResponse]:
    """镜头只读列表：从所有分镜聚合展开镜头，按项目归位，可选 project_id 过滤。"""
    storyboards_repo = getattr(container, "storyboards", None)
    if storyboards_repo is None:
        return []
    ep_to_proj = _episode_to_project(container)
    shots: list[ShotResponse] = []
    for storyboard in storyboards_repo.list_all():
        proj_id = ep_to_proj.get(storyboard.episode_id, "")
        if project_id and proj_id != project_id:
            continue
        for shot in storyboard.shots:
            shots.append(
                ShotResponse(
                    id=shot.id,
                    project_id=proj_id,
                    episode_id=storyboard.episode_id,
                    storyboard_id=storyboard.id,
                    scene_id=shot.scene_id,
                    shot_index=shot.shot_index,
                    duration_sec=shot.duration_sec,
                    shot_size=str(shot.camera_plan.shot_size),
                    dramatic_purpose=shot.dramatic_purpose,
                    location=shot.location,
                    character_ids=list(shot.character_ids),
                    has_image=shot.image_artifact_id is not None,
                    has_video=shot.video_artifact_id is not None,
                    locked=shot.locked,
                )
            )
    return shots
