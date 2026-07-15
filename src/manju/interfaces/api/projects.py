"""Project / Episode 相关 HTTP 端点。"""
from fastapi import APIRouter, Depends, HTTPException, status

from manju.domain.project import Episode, EpisodeSuggestion, PlatformProfile, Project
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    CreateProjectRequest,
    EpisodePlanJobResponse,
    EpisodeResponse,
    GenerateEpisodePlanRequest,
    ImportNovelRequest,
    NovelChapterDetailResponse,
    NovelChapterResponse,
    PlanEpisodesFromAnalysisRequest,
    PlanEpisodesRequest,
    ProjectResponse,
)

router = APIRouter(tags=["projects"])


def _present_project(project: Project, novel_title: str | None = None) -> ProjectResponse:
    return ProjectResponse(
        id=project.id,
        title=project.title,
        genre=project.genre,
        status=str(project.status),
        total_episodes=project.total_episodes,
        novel_id=project.novel_id,
        novel_title=novel_title,
    )


def _project_with_novel(container: Container, project: Project) -> ProjectResponse:
    """装配项目响应并回带源小说标题（若引用了小说）。"""
    novel_title = None
    if project.novel_id:
        novel = container.uow.novels.get(project.novel_id)
        novel_title = novel.title if novel else None
    return _present_project(project, novel_title)


def _present_episode(episode: Episode) -> EpisodeResponse:
    return EpisodeResponse(
        id=episode.id,
        episode_number=episode.episode_number,
        title=episode.title,
        status=str(episode.status),
        source_chapter_range=episode.source_chapter_range,
    )


def _require_project(container: Container, project_id: str) -> Project:
    project = container.uow.projects.get(project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="project not found")
    return project


@router.post("/projects", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: CreateProjectRequest,
    container: Container = Depends(get_container),
) -> ProjectResponse:
    if payload.novel_id and container.uow.novels.get(payload.novel_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="referenced novel not found"
        )
    project = Project.create(
        title=payload.title,
        genre=payload.genre,
        synopsis=payload.synopsis,
        target_platform=PlatformProfile(
            platform=payload.platform,
            target_duration_sec=payload.target_duration_sec,
            aspect_ratio=payload.aspect_ratio,
        ),
        total_episodes=payload.total_episodes,
        novel_id=payload.novel_id,
    )
    with container.uow:
        container.uow.projects.add(project)
        container.uow.commit()
    return _project_with_novel(container, project)


@router.get("/projects", response_model=list[ProjectResponse])
def list_projects(container: Container = Depends(get_container)) -> list[ProjectResponse]:
    return [_project_with_novel(container, p) for p in container.uow.projects.list_all()]


@router.get("/projects/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: str, container: Container = Depends(get_container)
) -> ProjectResponse:
    return _project_with_novel(container, _require_project(container, project_id))


@router.get("/projects/{project_id}/episodes", response_model=list[EpisodeResponse])
def list_project_episodes(
    project_id: str, container: Container = Depends(get_container)
) -> list[EpisodeResponse]:
    project = _require_project(container, project_id)
    return [_present_episode(e) for e in (project.episodes or [])]


@router.post(
    "/projects/{project_id}/novel/import",
    response_model=NovelChapterResponse,
    status_code=status.HTTP_201_CREATED,
)
def import_novel(
    project_id: str,
    payload: ImportNovelRequest,
    container: Container = Depends(get_container),
) -> NovelChapterResponse:
    project = _require_project(container, project_id)
    with container.uow:
        chapter = project.import_source_novel(
            chapter_number=payload.chapter_number,
            title=payload.title,
            content=payload.content,
            summary=payload.summary,
        )
        container.uow.projects.add(project)
        container.uow.commit()
    return NovelChapterResponse(
        id=chapter.id, chapter_number=chapter.chapter_number, title=chapter.title
    )


@router.get(
    "/projects/{project_id}/novel/chapters",
    response_model=list[NovelChapterDetailResponse],
)
def list_novel_chapters(
    project_id: str, container: Container = Depends(get_container)
) -> list[NovelChapterDetailResponse]:
    """列出项目已导入的小说章节（按章节号升序），供小说管理页展示。"""
    project = _require_project(container, project_id)
    chapters = sorted(
        project.novel_chapters or [], key=lambda c: c.chapter_number
    )
    return [
        NovelChapterDetailResponse(
            id=c.id,
            chapter_number=c.chapter_number,
            title=c.title,
            content=c.content,
            summary=c.summary,
        )
        for c in chapters
    ]


@router.post(
    "/projects/{project_id}/episodes/plan",
    response_model=list[EpisodeResponse],
    status_code=status.HTTP_201_CREATED,
)
def plan_episodes(
    project_id: str,
    payload: PlanEpisodesRequest,
    container: Container = Depends(get_container),
) -> list[EpisodeResponse]:
    project = _require_project(container, project_id)
    specs = [(e.episode_number, e.title, e.synopsis) for e in payload.episodes]
    try:
        with container.uow:
            planned = project.plan_episodes(specs)
            container.uow.projects.add(project)
            for episode in planned:
                container.uow.episodes.add(episode)
            container.uow.commit()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return [_present_episode(e) for e in planned]


@router.post(
    "/projects/{project_id}/episodes/plan-from-analysis",
    response_model=list[EpisodeResponse],
    status_code=status.HTTP_201_CREATED,
)
def plan_episodes_from_analysis(
    project_id: str,
    payload: PlanEpisodesFromAnalysisRequest,
    container: Container = Depends(get_container),
) -> list[EpisodeResponse]:
    """按源小说分析报告⑥改编分集建议批量生成剧集（含取材章节范围）。"""
    project = _require_project(container, project_id)
    if not project.novel_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="project is not linked to a novel",
        )
    analysis = container.novel_analysis_service.get_report(project.novel_id)
    if analysis is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="source novel has no analysis report yet",
        )
    raw = analysis.episode_suggestions()
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="analysis has no episode adaptation suggestions",
        )

    wanted = set(payload.episode_numbers)
    suggestions: list[EpisodeSuggestion] = []
    for item in raw:
        number = int(item.get("episode_number", 0))
        if wanted and number not in wanted:
            continue
        chapter_range = item.get("source_chapter_range")
        suggestions.append(
            EpisodeSuggestion(
                episode_number=number,
                title=str(item.get("title", f"第{number}集")),
                source_chapter_range=(
                    tuple(chapter_range) if isinstance(chapter_range, (list, tuple)) else None
                ),
                hook=str(item.get("hook", "")),
            )
        )
    if not suggestions:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="no matching episode suggestions",
        )

    try:
        with container.uow:
            planned = project.plan_episodes_from_suggestions(suggestions)
            container.uow.projects.add(project)
            for episode in planned:
                container.uow.episodes.add(episode)
            container.uow.commit()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return [_present_episode(e) for e in planned]


def _present_episode_plan_job(job) -> EpisodePlanJobResponse:
    return EpisodePlanJobResponse(
        job_id=job.job_id,
        project_id=job.project_id,
        status=str(job.status),
        total=job.total,
        completed=job.completed,
        error=job.error,
    )


@router.post(
    "/projects/{project_id}/episodes/plan-job",
    response_model=EpisodePlanJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_episode_plan_job(
    project_id: str,
    payload: GenerateEpisodePlanRequest,
    container: Container = Depends(get_container),
) -> EpisodePlanJobResponse:
    """按目标集数实时调 LLM 生成分集方案（后台任务），生成后清空旧剧集整体重建。

    目标集数缺省时回退项目设定的 total_episodes，保证「项目设几集就生成几集」。
    长篇分批调用耗时分钟级，故走后台任务 + 前端轮询进度。
    """
    project = _require_project(container, project_id)
    if not project.novel_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="project is not linked to a novel",
        )
    novel = container.uow.novels.get(project.novel_id)
    if novel is None or novel.chapter_count == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="source novel not found or has no chapters",
        )

    target = payload.target_episode_count or project.total_episodes
    if target <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="target episode count must be positive",
        )

    factory = container.llm_provider_factory
    provider_id = payload.provider_id
    if provider_id and not factory.is_configured(provider_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"llm provider not configured: {provider_id}",
        )
    if not provider_id:
        default = factory.default_provider()
        if default is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="no llm provider configured",
            )
        provider_id = default.provider_id

    def _build_generator():
        return container.build_episode_plan_generator(
            provider_id, payload.model_id or None
        )

    def _apply_plan(suggestions: list[EpisodeSuggestion]) -> None:
        # 在任务线程内重新取项目，按目标集数整体重建剧集并持久化（清空旧集）。
        with container.uow:
            current = container.uow.projects.get(project_id)
            if current is None:
                raise ValueError("project not found")
            old_ids = [e.id for e in (current.episodes or [])]
            rebuilt = current.replace_episodes_from_suggestions(suggestions)
            for old_id in old_ids:
                container.uow.episodes.delete(old_id)
            container.uow.projects.add(current)
            for episode in rebuilt:
                container.uow.episodes.add(episode)
            container.uow.commit()

    job = container.episode_plan_job_manager.start(
        project_id=project_id,
        novel=novel,
        target_episode_count=target,
        generator_builder=_build_generator,
        plan_applier=_apply_plan,
    )
    return _present_episode_plan_job(job)


@router.get(
    "/projects/{project_id}/episodes/plan-job/{job_id}",
    response_model=EpisodePlanJobResponse,
)
def get_episode_plan_job(
    project_id: str,
    job_id: str,
    container: Container = Depends(get_container),
) -> EpisodePlanJobResponse:
    """查询分集生成任务状态（前端轮询）。完成后再拉 /episodes 取真实剧集列表。"""
    _require_project(container, project_id)
    job = container.episode_plan_job_manager.get(job_id)
    if job is None or job.project_id != project_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="episode plan job not found"
        )
    return _present_episode_plan_job(job)
