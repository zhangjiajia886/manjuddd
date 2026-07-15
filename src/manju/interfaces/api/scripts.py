"""单集剧本（EpisodeScript）端点：小说→剧本链路的 list / create / from-novel。

GET  /episodes/{episode_id}/scripts              列出本集全部剧本。
POST /episodes/{episode_id}/scripts              手工创建剧本（直接给定意图/结构/节拍）。
POST /episodes/{episode_id}/scripts/from-novel   从小说章节实时调 LLM 生成剧本，
                                                 并抽取角色/场景渲染为 prompt 实例落库。

from-novel 是 Phase 3 的核心：打通「小说→剧本」并把角色/场景实体化为可管理 prompt。
"""
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status

from manju.domain.project import Episode, Project
from manju.domain.story import (
    Beat,
    CreativeIntent,
    DialogueLine,
    DramaticStructure,
    EpisodeScript,
    StructureBeat,
)
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    BeatIO,
    CreateEpisodeScriptRequest,
    CreativeIntentIO,
    DialogueLineIO,
    DramaticStructureIO,
    EpisodeScriptResponse,
    GenerateScriptFromNovelRequest,
    StructureBeatIO,
)

router = APIRouter(tags=["episode-scripts"])


def _present(script: EpisodeScript) -> EpisodeScriptResponse:
    return EpisodeScriptResponse(
        id=script.id,
        episode_id=script.episode_id,
        status=str(script.status),
        creative_intent=CreativeIntentIO(
            genre=script.creative_intent.genre,
            selling_points=list(script.creative_intent.selling_points),
            target_audience=script.creative_intent.target_audience,
            tone=script.creative_intent.tone,
            platform=script.creative_intent.platform,
        ),
        structure=DramaticStructureIO(
            hook=script.structure.hook,
            beats=[
                StructureBeatIO(
                    index=b.index, name=b.name, purpose=b.purpose, emotion=b.emotion
                )
                for b in script.structure.beats
            ],
        ),
        beats=[
            BeatIO(
                index=b.index,
                summary=b.summary,
                emotion_in=b.emotion_in,
                emotion_out=b.emotion_out,
                dialogue_lines=[
                    DialogueLineIO(
                        character=d.character, text=d.text, emotion=d.emotion
                    )
                    for d in b.dialogue_lines
                ],
            )
            for b in script.beats
        ],
    )


def _find_episode(container: Container, episode_id: str) -> tuple[Project, Episode]:
    """按 episode_id 定位剧集及其项目；缺失时 404。"""
    episodes_repo = getattr(container.uow, "episodes", None)
    episode = episodes_repo.get(episode_id) if episodes_repo else None
    if episode is not None:
        project = container.uow.projects.get(episode.project_id)
        if project is not None:
            return project, episode
    # 内存态或未单独落库时，回退遍历项目的内嵌剧集。
    for project in container.uow.projects.list_all():
        for ep in project.episodes or []:
            if ep.id == episode_id:
                return project, ep
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="episode not found")


def _commit(container: Container) -> None:
    commit = getattr(container.uow, "commit", None)
    if callable(commit) and hasattr(container.uow, "session_registry"):
        container.uow.commit()


@router.get(
    "/episodes/{episode_id}/scripts", response_model=list[EpisodeScriptResponse]
)
def list_episode_scripts(
    episode_id: str, container: Container = Depends(get_container)
) -> list[EpisodeScriptResponse]:
    scripts = container.uow.episode_scripts.list_by_episode(episode_id)
    return [_present(s) for s in scripts]


@router.post(
    "/episodes/{episode_id}/scripts",
    response_model=EpisodeScriptResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_episode_script(
    episode_id: str,
    payload: CreateEpisodeScriptRequest,
    container: Container = Depends(get_container),
) -> EpisodeScriptResponse:
    """手工创建剧本：直接给定意图、结构与节拍（供人工录入或前端编辑保存）。"""
    _find_episode(container, episode_id)
    try:
        intent = CreativeIntent(
            genre=payload.creative_intent.genre,
            selling_points=tuple(payload.creative_intent.selling_points),
            target_audience=payload.creative_intent.target_audience,
            tone=payload.creative_intent.tone,
            platform=payload.creative_intent.platform,
        )
        structure = DramaticStructure(
            beats=tuple(
                StructureBeat(
                    index=b.index, name=b.name, purpose=b.purpose, emotion=b.emotion
                )
                for b in payload.structure.beats
            ),
            hook=payload.structure.hook,
        )
        beats = [
            Beat(
                id=str(uuid4()),
                index=i,
                summary=b.summary,
                emotion_in=b.emotion_in,
                emotion_out=b.emotion_out,
                dialogue_lines=[
                    DialogueLine(
                        character=d.character, text=d.text, emotion=d.emotion
                    )
                    for d in b.dialogue_lines
                ],
            )
            for i, b in enumerate(payload.beats, start=1)
        ]
        script = EpisodeScript(
            id=str(uuid4()),
            episode_id=episode_id,
            creative_intent=intent,
            structure=structure,
            beats=beats,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    container.uow.episode_scripts.add(script)
    _commit(container)
    return _present(script)


@router.post(
    "/episodes/{episode_id}/scripts/from-novel",
    response_model=EpisodeScriptResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_script_from_novel(
    episode_id: str,
    payload: GenerateScriptFromNovelRequest,
    container: Container = Depends(get_container),
) -> EpisodeScriptResponse:
    """从小说章节实时调 LLM 生成剧本，并抽取角色/场景渲染为 prompt 实例落库。"""
    project, episode = _find_episode(container, episode_id)
    if not project.novel_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="project is not linked to a novel",
        )
    novel = container.uow.novels.get(project.novel_id)
    if novel is None or not novel.chapters:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="source novel not found or has no chapters",
        )

    provider_id = _resolve_provider(container, payload.provider_id)
    chapter_text = _chapter_text(novel, episode)

    try:
        generator = container.build_script_generator(
            provider_id, payload.model_id or None
        )
        script = generator.generate(
            episode_id=episode_id,
            project_title=project.title,
            genre=project.genre,
            platform=project.target_platform.platform,
            episode_number=episode.episode_number,
            episode_title=episode.title,
            synopsis=episode.synopsis,
            chapter_text=chapter_text,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - LLM/网络异常统一转 502
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"剧本生成失败：{exc}",
        ) from exc

    container.uow.episode_scripts.add(script)

    # 剧本落库后抽取角色/场景并实体化为 prompt 实例；抽取失败不回滚剧本，
    # 只是本次未产出实例（可稍后重试抽取），保证剧本产出这一主结果稳定可见。
    try:
        extractor = container.build_script_entity_extractor(
            provider_id, payload.model_id or None
        )
        extractor.extract(project.id, script)
    except Exception:  # noqa: BLE001 - 抽取失败不应吞掉剧本产出
        import logging

        logging.getLogger("manju.workflow").exception(
            "角色/场景 prompt 抽取失败 | episode=%s", episode_id
        )

    _commit(container)
    return _present(script)


def _resolve_provider(container: Container, provider_id: str) -> str:
    """校验/回退文本供应商：指定则须已配置，否则回退默认供应商。"""
    factory = container.llm_provider_factory
    if provider_id:
        if not factory.is_configured(provider_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"llm provider not configured: {provider_id}",
            )
        return provider_id
    default = factory.default_provider()
    if default is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="no llm provider configured",
        )
    return default.provider_id


def _chapter_text(novel, episode: Episode) -> str:
    """按剧集取材章节范围拼接小说正文；无范围时回退首章。"""
    rng = episode.source_chapter_range
    if rng:
        start, end = rng
        picked = [c for c in novel.chapters if start <= c.chapter_number <= end]
    else:
        picked = novel.chapters[:1]
    return "\n\n".join(
        f"第{c.chapter_number}章《{c.title}》\n{c.content}" for c in picked
    )
