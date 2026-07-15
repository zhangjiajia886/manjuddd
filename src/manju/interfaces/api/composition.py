"""音频与合成 HTTP 端点（§19 P2）：从分镜 + 台词运行成片合成链路。

POST /compose
- 按 storyboard_id 定位分镜，按 dialogue 把台词归到镜头，运行音频规划 + 合成链路。
- simulate_failure=true 时模拟合成失败：返回 failed 状态并保留中间资产，供携 job_id 重试。
- 传入 job_id 复用既有 ComposeJob（重试/重剪），保留其已登记的中间资产并升版成片。
- 成功时持久化产出 Artifact 与 FinalVideo，返回成片版本。

GET /workflow-runs/{run_id}/storyboard-preview
- 返回该运行所属剧集最新分镜的镜头列表（含自动组装的台词），供合成页预览。

POST /workflow-runs/{run_id}/compose-all
- 自动取该运行剧集最新分镜，用分镜阶段产出的镜头台词组装 dialogue，一键批量合成，
  无需人工逐镜输入镜号与台词。
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from manju.application.composition.media_store import MEDIA_URI_SCHEME
from manju.domain.composition import (
    FinalReview,
    FinalReviewDecision,
    PlatformExportSpec,
    PublishPackage,
)
from manju.application.progress_events import ProgressEventType
from manju.domain.story import DialogueLine
from manju.domain.storyboard import Storyboard
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    ComposeArtifactDetailResponse,
    ComposeArtifactResponse,
    ComposeJobDetailResponse,
    ComposeLogEntryResponse,
    ComposeRequest,
    ComposeResponse,
    EpisodeFinalVideosResponse,
    FinalReviewRequest,
    FinalReviewResponse,
    FinalVideoResponse,
    GenerateImagesResponse,
    GenerateVideosResponse,
    NovelComposeArtifactsResponse,
    ProjectComposeArtifactsResponse,
    ProjectEpisodeComposeArtifacts,
    PublishPackageRequest,
    PublishPackageResponse,
    ShotImageResultResponse,
    ShotPreviewResponse,
    ShotVideoResultResponse,
    StoryboardComposePreviewResponse,
)

router = APIRouter(tags=["composition"])

logger = logging.getLogger("manju.workflow")


def _resolve_dialogue(container: Container, shot) -> tuple[str, str, str]:
    """取镜头台词：用分镜阶段产出的真实台词；缺失则返回空，不做任何假数据回退。"""
    character, dialogue, emotion = container.shot_dialogues.get(shot.id, ("", "", ""))
    if dialogue:
        return character or "旁白", dialogue, emotion
    return "", "", ""


def _resolve_novel_id(container: Container, episode_id: str) -> str | None:
    """由 episode_id 解析其所属小说：episode→project→novel。任一环缺失返回 None。"""
    episode = container.uow.episodes.get(episode_id)
    if episode is None:
        return None
    project = container.uow.projects.get(episode.project_id)
    if project is None:
        return None
    return project.novel_id


def _build_compose_response(container: Container, result) -> ComposeResponse:
    """把合成结果落库并组装 HTTP 响应（含步骤日志），两个合成端点共用。"""
    # 先解析并回填小说归属，使 job 与各过程资产可按小说聚合查询。
    novel_id = _resolve_novel_id(container, result.job.episode_id)
    if novel_id:
        if result.job.novel_id is None:
            result.job.novel_id = novel_id
        for artifact in result.artifacts:
            if artifact.novel_id is None:
                artifact.novel_id = novel_id

    with container.uow:
        for artifact in result.artifacts:
            container.uow.artifacts.add(artifact)
        container.uow.commit()
    # job 落库须在 artifacts 之后：logs/intermediate_artifact_ids 指向已存在的资产。
    container.compose_jobs[result.job.id] = result.job

    final_video_response = None
    if result.final_video is not None:
        container.final_videos[result.final_video.id] = result.final_video
        fv = result.final_video
        final_video_response = FinalVideoResponse(
            id=fv.id, episode_id=fv.episode_id, version=fv.version,
            artifact_id=fv.artifact_id, duration_sec=fv.duration_sec,
        )

    # 把每步合成日志同步打到服务端日志（uvicorn 控制台可见）。
    for entry in result.logs:
        logger.info("合成步骤 | job=%s [%s] %s — %s",
                    result.job.id, entry.status, entry.title, entry.detail)

    return ComposeResponse(
        job_id=result.job.id,
        status=str(result.job.status),
        attempts=result.job.attempts,
        intermediate_artifact_ids=list(result.job.intermediate_artifact_ids),
        error_message=result.job.error_message,
        final_video=final_video_response,
        subtitle_artifact_id=result.subtitle_file.artifact_id if result.subtitle_file else None,
        logs=[
            ComposeLogEntryResponse(
                step=e.step, title=e.title, detail=e.detail, status=e.status,
                artifact_ids=list(e.artifact_ids),
            )
            for e in result.logs
        ],
    )


def _latest_storyboard_for_run(container: Container, run_id: str) -> tuple[str, Storyboard]:
    """按 run 找到其剧集最新分镜；找不到则抛 404/409。返回 (episode_id, storyboard)。"""
    run = container.uow.workflow_runs.get(run_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="workflow run not found"
        )
    episode_id = run.episode_id
    if not episode_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="该运行未关联剧集，无法合成"
        )
    candidates = [
        sb for sb in container.storyboards.list_all() if sb.episode_id == episode_id
    ]
    if not candidates:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="尚无分镜可合成，请先完成并通过分镜阶段",
        )
    # 取镜头最多的一版作为最新分镜（重跑会新建版本）。
    storyboard = max(candidates, key=lambda sb: (sb.version, len(sb.shots)))
    return episode_id, storyboard


def _preview_shot(container: Container, shot) -> ShotPreviewResponse:
    character, dialogue, emotion = _resolve_dialogue(container, shot)
    return ShotPreviewResponse(
        shot_id=shot.id,
        shot_index=shot.shot_index,
        shot_size=str(shot.camera_plan.shot_size),
        duration_sec=shot.duration_sec,
        description=shot.dramatic_purpose,
        character=character,
        dialogue=dialogue,
        emotion=emotion,
    )


@router.get(
    "/workflow-runs/{run_id}/storyboard-preview",
    response_model=StoryboardComposePreviewResponse,
)
def storyboard_compose_preview(
    run_id: str, container: Container = Depends(get_container)
) -> StoryboardComposePreviewResponse:
    """预览该运行可批量合成的分镜镜头（含自动台词），供合成页展示。"""
    episode_id, storyboard = _latest_storyboard_for_run(container, run_id)
    shots = [_preview_shot(container, s) for s in storyboard.shots]
    return StoryboardComposePreviewResponse(
        episode_id=episode_id,
        storyboard_id=storyboard.id,
        shot_count=len(shots),
        total_duration_sec=storyboard.total_duration_sec(),
        shots=shots,
    )


@router.post("/workflow-runs/{run_id}/compose-all", response_model=ComposeResponse)
def compose_all_shots(
    run_id: str, container: Container = Depends(get_container)
) -> ComposeResponse:
    """一键批量合成：取该运行剧集最新分镜，用镜头台词自动组装 dialogue 后合成成片。"""
    episode_id, storyboard = _latest_storyboard_for_run(container, run_id)

    dialogue_by_shot: dict[str, list[DialogueLine]] = {}
    for shot in storyboard.shots:
        character, text, emotion = _resolve_dialogue(container, shot)
        if not text:
            continue
        dialogue_by_shot.setdefault(shot.id, []).append(
            DialogueLine(character=character or "旁白", text=text, emotion=emotion)
        )

    logger.info(
        "开始批量合成 | run=%s episode=%s 分镜=%s 镜头数=%d 含台词镜头=%d",
        run_id,
        episode_id,
        storyboard.id,
        len(storyboard.shots),
        len(dialogue_by_shot),
    )

    try:
        result = container.composition_service.compose(
            storyboard=storyboard,
            dialogue_by_shot=dialogue_by_shot,
            episode_id=episode_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    response = _build_compose_response(container, result)
    logger.info(
        "批量合成结束 | run=%s job=%s 状态=%s",
        run_id,
        result.job.id,
        str(result.job.status),
    )
    return response


@router.post(
    "/workflow-runs/{run_id}/generate-images",
    response_model=GenerateImagesResponse,
)
def generate_shot_images(
    run_id: str, container: Container = Depends(get_container)
) -> GenerateImagesResponse:
    """镜头级批量出图 + 质量门禁：取该运行剧集最新分镜，逐镜头出图并绑定回镜头，
    每张产出落库后立即过质量门禁；未过门禁者沉淀到失败案例库（图资产 + 失败复盘），
    形成「产出即评、未过即沉淀」闭环，失败案例可被后续以图搜图反面规避。已锁定镜头跳过。
    """
    episode_id, storyboard = _latest_storyboard_for_run(container, run_id)

    batch = container.shot_image_service.generate_storyboard(
        storyboard=storyboard, stage_run_id=storyboard.id
    )

    gate_service = container.quality_gate_service
    gate_by_shot: dict[str, object] = {}
    with container.uow:
        for result in batch.results:
            if result.artifact is None:
                continue
            container.uow.artifacts.add(result.artifact)
            gate = gate_service.evaluate_artifact(
                artifact=result.artifact,
                shot_id=result.shot_id,
                stage_run_id=storyboard.id,
            )
            gate_by_shot[result.shot_id] = gate
            if gate.failed:
                container.image_assets[gate.image_asset.id] = gate.image_asset
                container.failure_case_images[gate.failure_case.id] = gate.failure_case
        container.storyboards.add(storyboard)
        container.uow.commit()

    for result in batch.generated:
        container.progress_broker.publish_event(
            workflow_run_id=run_id,
            event_type=ProgressEventType.ARTIFACT_GENERATED,
            payload={
                "shot_id": result.shot_id,
                "image_artifact_id": result.artifact.id if result.artifact else None,
            },
        )

    gate_failed = [g for g in gate_by_shot.values() if g.failed]
    logger.info(
        "镜头级出图+门禁结束 | run=%s episode=%s 分镜=%s 生成=%d 跳过=%d 失败=%d 门禁未过=%d",
        run_id, episode_id, storyboard.id,
        len(batch.generated), len(batch.skipped), len(batch.failed), len(gate_failed),
    )

    results: list[ShotImageResultResponse] = []
    for r in batch.results:
        gate = gate_by_shot.get(r.shot_id)
        results.append(
            ShotImageResultResponse(
                shot_id=r.shot_id,
                succeeded=r.succeeded,
                skipped=r.skipped,
                image_artifact_id=r.artifact.id if r.artifact else None,
                error_message=r.error_message,
                gate_passed=gate.passed if gate is not None else None,
                failure_case_id=(
                    gate.failure_case.id if gate is not None and gate.failed else None
                ),
            )
        )

    return GenerateImagesResponse(
        episode_id=episode_id,
        storyboard_id=storyboard.id,
        shot_count=len(storyboard.shots),
        generated_count=len(batch.generated),
        skipped_count=len(batch.skipped),
        failed_count=len(batch.failed),
        gate_failed_count=len(gate_failed),
        results=results,
    )


@router.post(
    "/workflow-runs/{run_id}/generate-videos",
    response_model=GenerateVideosResponse,
)
def generate_shot_videos(
    run_id: str, container: Container = Depends(get_container)
) -> GenerateVideosResponse:
    """镜头级批量视频生成：取该运行剧集最新分镜，逐镜头调视频模型产出 VIDEO 制品并绑定回镜头。

    与批量出图对称，是「动态视频漫剧」的关键一环：先出图再据图/prompt 生成动态镜头视频，
    产出的 video_artifact_id 供合成阶段拼接为成片。已锁定镜头跳过，保护既有成果。
    """
    episode_id, storyboard = _latest_storyboard_for_run(container, run_id)

    batch = container.shot_video_service.generate_storyboard(
        storyboard=storyboard, stage_run_id=storyboard.id
    )

    with container.uow:
        for result in batch.results:
            if result.artifact is not None:
                container.uow.artifacts.add(result.artifact)
        container.storyboards.add(storyboard)
        container.uow.commit()

    for result in batch.generated:
        container.progress_broker.publish_event(
            workflow_run_id=run_id,
            event_type=ProgressEventType.ARTIFACT_GENERATED,
            payload={
                "shot_id": result.shot_id,
                "video_artifact_id": result.artifact.id if result.artifact else None,
            },
        )

    logger.info(
        "镜头级视频生成结束 | run=%s episode=%s 分镜=%s 生成=%d 跳过=%d 失败=%d",
        run_id, episode_id, storyboard.id,
        len(batch.generated), len(batch.skipped), len(batch.failed),
    )

    return GenerateVideosResponse(
        episode_id=episode_id,
        storyboard_id=storyboard.id,
        shot_count=len(storyboard.shots),
        generated_count=len(batch.generated),
        skipped_count=len(batch.skipped),
        failed_count=len(batch.failed),
        results=[
            ShotVideoResultResponse(
                shot_id=r.shot_id,
                succeeded=r.succeeded,
                skipped=r.skipped,
                video_artifact_id=r.artifact.id if r.artifact else None,
                error_message=r.error_message,
            )
            for r in batch.results
        ],
    )


@router.post("/compose", response_model=ComposeResponse)
def compose_episode(
    payload: ComposeRequest, container: Container = Depends(get_container)
) -> ComposeResponse:
    storyboard = container.storyboards.get(payload.storyboard_id)
    if storyboard is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="storyboard not found"
        )

    dialogue_by_shot: dict[str, list[DialogueLine]] = {}
    for item in payload.dialogue:
        dialogue_by_shot.setdefault(item.shot_id, []).append(
            DialogueLine(character=item.character, text=item.text, emotion=item.emotion)
        )

    job = None
    if payload.job_id is not None:
        job = container.compose_jobs.get(payload.job_id)
        if job is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="compose job not found"
            )

    should_fail = (lambda _s: "simulated compose failure") if payload.simulate_failure else None

    try:
        result = container.composition_service.compose(
            storyboard=storyboard,
            dialogue_by_shot=dialogue_by_shot,
            episode_id=payload.episode_id,
            job=job,
            should_fail=should_fail,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return _build_compose_response(container, result)


# -- 过程资产 / 合成任务查询（P0：持久化展示，刷新可见，按小说聚合） --------------

def _present_compose_artifact(artifact) -> ComposeArtifactResponse:
    # 仅落地了真实字节的 media:// 资产可经 content 端点播放；留空/占位资产不可播。
    playable = artifact.uri.startswith(f"{MEDIA_URI_SCHEME}://")
    return ComposeArtifactResponse(
        id=artifact.id,
        artifact_type=str(artifact.artifact_type),
        status=str(artifact.status),
        uri=artifact.uri,
        novel_id=artifact.novel_id,
        compose_job_id=artifact.compose_job_id,
        compose_step=artifact.compose_step,
        shot_id=artifact.shot_id,
        revision=artifact.revision,
        created_at=artifact.created_at.isoformat() if artifact.created_at else None,
        content_type=artifact.media_content_type,
        duration_sec=artifact.media_duration_sec,
        byte_size=artifact.media_byte_size,
        playable=playable,
        content_url=f"/artifacts/{artifact.id}/content" if playable else None,
    )


def _present_final_video(fv) -> FinalVideoResponse:
    return FinalVideoResponse(
        id=fv.id, episode_id=fv.episode_id, version=fv.version,
        artifact_id=fv.artifact_id, duration_sec=fv.duration_sec,
    )


def _present_compose_job(job, artifacts) -> ComposeJobDetailResponse:
    """组装合成任务详情：附其名下过程资产（按 compose_job_id 过滤）。"""
    job_artifacts = [a for a in artifacts if a.compose_job_id == job.id]
    return ComposeJobDetailResponse(
        job_id=job.id,
        episode_id=job.episode_id,
        novel_id=job.novel_id,
        status=str(job.status),
        attempts=job.attempts,
        error_message=job.error_message,
        final_video=_present_final_video(job.final_video) if job.final_video else None,
        intermediate_artifact_ids=list(job.intermediate_artifact_ids),
        logs=[
            ComposeLogEntryResponse(
                step=e.step, title=e.title, detail=e.detail, status=e.status,
                artifact_ids=list(e.artifact_ids),
            )
            for e in job.logs
        ],
        artifacts=[_present_compose_artifact(a) for a in job_artifacts],
    )


@router.get("/compose-jobs/{job_id}", response_model=ComposeJobDetailResponse)
def get_compose_job(
    job_id: str, container: Container = Depends(get_container)
) -> ComposeJobDetailResponse:
    """合成任务详情：刷新后回放步骤日志与过程资产，不依赖前端缓存。"""
    job = container.compose_jobs.get(job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="compose job not found"
        )
    artifacts = [
        a for a in container.uow.artifacts.list_all() if a.compose_job_id == job_id
    ]
    return _present_compose_job(job, artifacts)


@router.get(
    "/compose-jobs/{job_id}/artifacts",
    response_model=list[ComposeArtifactResponse],
)
def list_compose_job_artifacts(
    job_id: str, container: Container = Depends(get_container)
) -> list[ComposeArtifactResponse]:
    """列出某合成任务名下的全部过程资产（按步骤/镜头归属）。"""
    if container.compose_jobs.get(job_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="compose job not found"
        )
    artifacts = [
        a for a in container.uow.artifacts.list_all() if a.compose_job_id == job_id
    ]
    return [_present_compose_artifact(a) for a in artifacts]


@router.get(
    "/artifacts/{artifact_id}/detail",
    response_model=ComposeArtifactDetailResponse,
)
def get_compose_artifact_detail(
    artifact_id: str, container: Container = Depends(get_container)
) -> ComposeArtifactDetailResponse:
    """单条过程资产详情：含可编辑载荷（供 P1+ 编辑/重跑）。"""
    artifact = container.uow.artifacts.get(artifact_id)
    if artifact is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="artifact not found"
        )
    return ComposeArtifactDetailResponse(
        **_present_compose_artifact(artifact).model_dump(),
        editable_payload=artifact.editable_payload,
    )


def _parse_range(range_header: str, total: int) -> tuple[int, int] | None:
    """解析单段 ``bytes=start-end`` Range；非法或不支持返回 None（按 200 全量回流）。"""
    if not range_header.startswith("bytes="):
        return None
    spec = range_header[len("bytes="):].split(",")[0].strip()
    if "-" not in spec:
        return None
    start_s, _, end_s = spec.partition("-")
    try:
        if not start_s:  # bytes=-N：末尾 N 字节
            length = int(end_s)
            if length <= 0:
                return None
            start = max(total - length, 0)
            end = total - 1
        else:
            start = int(start_s)
            end = int(end_s) if end_s else total - 1
    except ValueError:
        return None
    end = min(end, total - 1)
    if start > end or start >= total:
        return None
    return start, end


@router.get("/artifacts/{artifact_id}/content")
def get_artifact_content(
    artifact_id: str,
    request: Request,
    container: Container = Depends(get_container),
) -> Response:
    """流式回流过程资产的真实媒体字节，供前端 ``<audio>/<video>/<track>`` 播放。

    仅服务落地了真实字节的 ``media://`` 资产；fake:// 等未产出真实媒体的资产返回 404，
    与「无则留空」语义一致。支持单段 Range 请求（206），便于视频拖拽与边下边播。
    """
    artifact = container.uow.artifacts.get(artifact_id)
    if artifact is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="artifact not found")
    if not artifact.uri.startswith(f"{MEDIA_URI_SCHEME}://"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="artifact has no real media"
        )
    try:
        data, content_type = container.media_store.open_stream(artifact.uri)
    except KeyError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="media not found"
        ) from None

    total = len(data)
    headers = {"Accept-Ranges": "bytes", "Content-Type": content_type}
    range_header = request.headers.get("range")
    if range_header:
        rng = _parse_range(range_header, total)
        if rng is None:
            return Response(
                status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
                headers={"Content-Range": f"bytes */{total}", **headers},
            )
        start, end = rng
        headers["Content-Range"] = f"bytes {start}-{end}/{total}"
        return Response(
            content=data[start : end + 1],
            status_code=status.HTTP_206_PARTIAL_CONTENT,
            headers=headers,
            media_type=content_type,
        )
    return Response(content=data, headers=headers, media_type=content_type)


@router.get(
    "/novels/{novel_id}/compose-artifacts",
    response_model=NovelComposeArtifactsResponse,
)
def list_novel_compose_artifacts(
    novel_id: str, container: Container = Depends(get_container)
) -> NovelComposeArtifactsResponse:
    """按小说聚合其全部合成任务与过程资产，供小说详情页「成片与过程资产」Tab。

    以冗余的 ``novel_id`` 列过滤过程资产，由资产的 ``compose_job_id`` 反查合成任务（去重），
    兼容内存与 SQL 两种后端（compose_jobs 仓储无遍历接口，故经资产反查）。
    """
    artifacts = [
        a for a in container.uow.artifacts.list_all() if a.novel_id == novel_id
    ]
    job_ids: list[str] = []
    for a in artifacts:
        if a.compose_job_id and a.compose_job_id not in job_ids:
            job_ids.append(a.compose_job_id)

    jobs: list[ComposeJobDetailResponse] = []
    final_videos: list[FinalVideoResponse] = []
    for job_id in job_ids:
        job = container.compose_jobs.get(job_id)
        if job is None:
            continue
        jobs.append(_present_compose_job(job, artifacts))
        if job.final_video is not None:
            final_videos.append(_present_final_video(job.final_video))

    return NovelComposeArtifactsResponse(
        novel_id=novel_id, jobs=jobs, final_videos=final_videos
    )


@router.get(
    "/projects/{project_id}/compose-artifacts",
    response_model=ProjectComposeArtifactsResponse,
)
def list_project_compose_artifacts(
    project_id: str, container: Container = Depends(get_container)
) -> ProjectComposeArtifactsResponse:
    """按项目聚合其全部剧集的合成任务与过程资产，供项目详情页「成片与过程资产」Tab。

    过程资产 ``owner_id`` 为 episode_id，经 ``episode.project_id`` 过滤本项目资产，
    由 ``compose_job_id`` 反查 job、``job.episode_id`` 归组（沿用 P0「经资产反查 job」
    范式，兼容内存/SQL）。空项目返回空 episodes，绝不串入他项目资产。
    """
    project = container.uow.projects.get(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="project not found"
        )

    # 仅取归属本项目剧集、且属于某合成任务的过程资产；按 episode 归组并保序去重 job。
    episode_cache: dict[str, object | None] = {}

    def _episode_of(episode_id: str):
        if episode_id not in episode_cache:
            episode_cache[episode_id] = container.uow.episodes.get(episode_id)
        return episode_cache[episode_id]

    project_artifacts: list = []
    job_ids_by_episode: dict[str, list[str]] = {}
    for a in container.uow.artifacts.list_all():
        if not a.compose_job_id or a.owner_type != "episode":
            continue
        episode = _episode_of(a.owner_id)
        if episode is None or episode.project_id != project_id:
            continue
        project_artifacts.append(a)
        bucket = job_ids_by_episode.setdefault(a.owner_id, [])
        if a.compose_job_id not in bucket:
            bucket.append(a.compose_job_id)

    episodes: list[ProjectEpisodeComposeArtifacts] = []
    for episode_id, job_ids in job_ids_by_episode.items():
        episode = _episode_of(episode_id)
        jobs: list[ComposeJobDetailResponse] = []
        for job_id in job_ids:
            job = container.compose_jobs.get(job_id)
            if job is None:
                continue
            jobs.append(_present_compose_job(job, project_artifacts))
        episodes.append(
            ProjectEpisodeComposeArtifacts(
                episode_id=episode_id,
                episode_number=getattr(episode, "episode_number", None),
                title=getattr(episode, "title", None),
                jobs=jobs,
            )
        )

    # 按剧集序号稳定排序（无序号者置后），便于前端顺序展示。
    episodes.sort(key=lambda e: (e.episode_number is None, e.episode_number or 0))
    return ProjectComposeArtifactsResponse(
        project_id=project_id, novel_id=project.novel_id, episodes=episodes
    )


# ---------------------------------------------------------------------------
# 成片终审（FinalReview）与发布分发（PublishPackage）
# ---------------------------------------------------------------------------

def _present_review(review: FinalReview) -> FinalReviewResponse:
    return FinalReviewResponse(
        id=review.id,
        final_video_id=review.final_video_id,
        reviewer_id=review.reviewer_id,
        decision=str(review.decision),
        comment=review.comment,
    )


def _present_package(package: PublishPackage) -> PublishPackageResponse:
    spec = package.export_spec
    return PublishPackageResponse(
        id=package.id,
        final_video_id=package.final_video_id,
        platform=spec.platform,
        width=spec.width,
        height=spec.height,
        bitrate_kbps=spec.bitrate_kbps,
        container=spec.container,
        max_duration_sec=spec.max_duration_sec,
    )


@router.get(
    "/episodes/{episode_id}/final-videos",
    response_model=EpisodeFinalVideosResponse,
)
def list_episode_final_videos(
    episode_id: str, container: Container = Depends(get_container)
) -> EpisodeFinalVideosResponse:
    """按剧集列出成片及其终审记录，供成片终审页聚合展示。"""
    final_videos = container.final_videos.list_by_episode(episode_id)
    final_videos.sort(key=lambda fv: fv.version)
    reviews: list[FinalReviewResponse] = []
    for fv in final_videos:
        for review in container.final_reviews.list_by_final_video(fv.id):
            reviews.append(_present_review(review))
    return EpisodeFinalVideosResponse(
        episode_id=episode_id,
        final_videos=[
            FinalVideoResponse(
                id=fv.id, episode_id=fv.episode_id, version=fv.version,
                artifact_id=fv.artifact_id, duration_sec=fv.duration_sec,
            )
            for fv in final_videos
        ],
        reviews=reviews,
    )


@router.post(
    "/final-videos/{final_video_id}/review",
    response_model=FinalReviewResponse,
    status_code=status.HTTP_201_CREATED,
)
def review_final_video(
    final_video_id: str,
    payload: FinalReviewRequest,
    container: Container = Depends(get_container),
) -> FinalReviewResponse:
    """对成片发起终审：记录 approved/rejected 决策与意见。"""
    if container.final_videos.get(final_video_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="final video not found"
        )
    try:
        review = FinalReview.record(
            final_video_id=final_video_id,
            reviewer_id=payload.reviewer_id,
            decision=FinalReviewDecision(payload.decision),
            comment=payload.comment,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    container.final_reviews[review.id] = review
    return _present_review(review)


@router.get("/publish-packages", response_model=list[PublishPackageResponse])
def list_publish_packages(
    container: Container = Depends(get_container),
) -> list[PublishPackageResponse]:
    """列出全部发布包，供发布分发页展示。"""
    return [_present_package(p) for p in container.publish_packages.list_all()]


@router.post(
    "/publish-packages",
    response_model=PublishPackageResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_publish_package(
    payload: PublishPackageRequest,
    container: Container = Depends(get_container),
) -> PublishPackageResponse:
    """据成片 + 平台导出规格创建发布包；成片时长须满足平台时长上限，否则 422。"""
    final_video = container.final_videos.get(payload.final_video_id)
    if final_video is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="final video not found"
        )
    try:
        export_spec = PlatformExportSpec(
            platform=payload.platform,
            width=payload.width,
            height=payload.height,
            bitrate_kbps=payload.bitrate_kbps,
            container=payload.container,
            max_duration_sec=payload.max_duration_sec,
        )
        package = PublishPackage.create(final_video, export_spec)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    container.publish_packages[package.id] = package
    return _present_package(package)
