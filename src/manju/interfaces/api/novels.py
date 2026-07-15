"""Novel 全局原料库 HTTP 端点（二期 M-A1）。

小说为全局独立聚合，与 Project 平级。本路由负责上传录入、切章、章节维护与查询。
分析与知识库入库由后续里程碑的独立端点提供，互不前置依赖。
"""
import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse

from manju.application.novel.upload_job_manager import UploadJob, decode_upload
from manju.domain.novel import ChapterSplitStrategy, Novel, NovelSummary
from manju.domain.novel_analysis import (
    DIMENSION_LABELS,
    AnalysisDimension,
    NovelAnalysis,
)
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    AnalysisJobResponse,
    AnalyzeNovelRequest,
    AskNovelKnowledgeRequest,
    CreateNovelRequest,
    DimensionResultResponse,
    IndexJobResponse,
    IndexNovelKnowledgeRequest,
    IndexNovelKnowledgeResponse,
    LLMModelsResponse,
    LLMProviderResponse,
    MergeChaptersRequest,
    NovelAnalysisResponse,
    NovelChapterFullResponse,
    NovelDetailResponse,
    NovelKnowledgeHitResponse,
    NovelResponse,
    RenameChapterRequest,
    ReorderChaptersRequest,
    SearchNovelKnowledgeRequest,
    UploadJobResponse,
)

router = APIRouter(tags=["novels"])


def _present_chapter(chapter) -> NovelChapterFullResponse:
    return NovelChapterFullResponse(
        id=chapter.id,
        chapter_number=chapter.chapter_number,
        title=chapter.title,
        content=chapter.content,
        word_count=chapter.word_count,
    )


def _present_novel(novel: Novel) -> NovelResponse:
    return NovelResponse(
        id=novel.id,
        title=novel.title,
        author=novel.author,
        chapter_count=novel.chapter_count,
        word_count=novel.word_count,
        analysis_status=str(novel.analysis_status),
        knowledge_status=str(novel.knowledge_status),
        genre=novel.genre,
        tags=list(novel.tags),
        description=novel.description,
    )


def _present_summary(summary: NovelSummary) -> NovelResponse:
    """列表读模型 -> 响应（不含章节正文）。"""
    return NovelResponse(
        id=summary.id,
        title=summary.title,
        author=summary.author,
        chapter_count=summary.chapter_count,
        word_count=summary.word_count,
        analysis_status=str(summary.analysis_status),
        knowledge_status=str(summary.knowledge_status),
        genre=summary.genre,
        tags=list(summary.tags),
        description=summary.description,
    )


def _present_detail(novel: Novel) -> NovelDetailResponse:
    return NovelDetailResponse(
        id=novel.id,
        title=novel.title,
        author=novel.author,
        chapter_count=novel.chapter_count,
        word_count=novel.word_count,
        analysis_status=str(novel.analysis_status),
        knowledge_status=str(novel.knowledge_status),
        genre=novel.genre,
        tags=list(novel.tags),
        description=novel.description,
        chapters=[_present_chapter(c) for c in novel.chapters],
    )


def _require_novel(container: Container, novel_id: str) -> Novel:
    novel = container.uow.novels.get(novel_id)
    if novel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="novel not found")
    return novel


@router.post("/novels", response_model=NovelDetailResponse, status_code=status.HTTP_201_CREATED)
def create_novel(
    payload: CreateNovelRequest,
    container: Container = Depends(get_container),
) -> NovelDetailResponse:
    novel = Novel.create(
        title=payload.title,
        author=payload.author,
        raw_content=payload.content,
        split_strategy=ChapterSplitStrategy(payload.split_strategy),
    )
    with container.uow:
        container.uow.novels.add(novel)
        container.uow.commit()
    return _present_detail(novel)


def _resolve_title(title: str, filename: str | None) -> str:
    """标题留空时取文件名（去路径与扩展名），仍为空则用占位标题。"""
    resolved = title.strip()
    if resolved:
        return resolved
    name = (filename or "").rsplit("/", 1)[-1]
    return name.rsplit(".", 1)[0].strip() or "未命名小说"


def _present_upload_job(job: UploadJob) -> UploadJobResponse:
    return UploadJobResponse(
        job_id=job.job_id,
        status=str(job.status),
        stage=str(job.stage),
        progress=job.progress,
        novel_id=job.novel_id,
        title=job.title,
        chapter_count=job.chapter_count,
        error=job.error,
    )


@router.post(
    "/novels/upload",
    response_model=NovelDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_novel(
    file: UploadFile = File(...),
    title: str = Form(""),
    author: str = Form(""),
    split_strategy: str = Form("auto"),
    container: Container = Depends(get_container),
) -> NovelDetailResponse:
    """直接上传小说文件录入（multipart，同步）。

    相比 JSON 粘贴整本正文，文件以二进制流上传更高效，避免长篇大文本走 JSON
    序列化/传输导致的请求超时。标题缺省时取文件名（去扩展名）。
    长篇大文件建议改用 ``/novels/upload/jobs`` 异步端点，避免请求级等待。
    """
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="文件内容为空")
    content = decode_upload(raw)

    strategy = split_strategy if split_strategy in ("auto", "single") else "auto"
    novel = Novel.create(
        title=_resolve_title(title, file.filename),
        author=author,
        raw_content=content,
        split_strategy=ChapterSplitStrategy(strategy),
    )
    with container.uow:
        container.uow.novels.add(novel)
        container.uow.commit()
    return _present_detail(novel)


@router.post(
    "/novels/upload/jobs",
    response_model=UploadJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_upload_job(
    file: UploadFile = File(...),
    title: str = Form(""),
    author: str = Form(""),
    split_strategy: str = Form("auto"),
    container: Container = Depends(get_container),
) -> UploadJobResponse:
    """发起异步上传任务，立即返回任务快照（202）。

    文件字节在请求协程内读取，解码/切章/落库在后台线程执行，前端轮询
    ``/novels/upload/jobs/{job_id}`` 获取阶段与进度，彻底避免长篇上传的请求超时。
    """
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="文件内容为空")

    job = container.novel_upload_job_manager.start(
        raw=raw,
        title=_resolve_title(title, file.filename),
        author=author,
        split_strategy=split_strategy,
    )
    return _present_upload_job(job)


@router.get("/novels/upload/jobs/{job_id}", response_model=UploadJobResponse)
def get_upload_job(
    job_id: str, container: Container = Depends(get_container)
) -> UploadJobResponse:
    """查询异步上传任务状态（前端轮询进度条）。"""
    job = container.novel_upload_job_manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="upload job not found")
    return _present_upload_job(job)


@router.get("/novels", response_model=list[NovelResponse])
def list_novels(container: Container = Depends(get_container)) -> list[NovelResponse]:
    return [_present_summary(s) for s in container.uow.novels.list_summaries()]


@router.get("/novels/{novel_id}", response_model=NovelDetailResponse)
def get_novel(
    novel_id: str, container: Container = Depends(get_container)
) -> NovelDetailResponse:
    return _present_detail(_require_novel(container, novel_id))


@router.delete("/novels/{novel_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_novel(
    novel_id: str, container: Container = Depends(get_container)
) -> None:
    """删除小说及其级联数据：知识库向量 + 分析报告 + 小说本体。

    先清理依赖（向量/分析报告），再删小说本体，保证不残留孤儿数据。向量删除
    复用知识库服务（知道 collection 命名），分析报告与小说本体走各自仓储。
    """
    _require_novel(container, novel_id)
    container.novel_knowledge_service.delete_index(novel_id)
    container.novel_analyses.delete(novel_id)
    with container.uow:
        container.uow.novels.delete(novel_id)
        container.uow.commit()


@router.patch("/novels/{novel_id}/chapters/rename", response_model=NovelDetailResponse)
def rename_chapter(
    novel_id: str,
    payload: RenameChapterRequest,
    container: Container = Depends(get_container),
) -> NovelDetailResponse:
    novel = _require_novel(container, novel_id)
    try:
        with container.uow:
            novel.rename_chapter(payload.chapter_id, payload.title)
            container.uow.novels.add(novel)
            container.uow.commit()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _present_detail(novel)


@router.patch("/novels/{novel_id}/chapters/merge", response_model=NovelDetailResponse)
def merge_chapters(
    novel_id: str,
    payload: MergeChaptersRequest,
    container: Container = Depends(get_container),
) -> NovelDetailResponse:
    novel = _require_novel(container, novel_id)
    try:
        with container.uow:
            novel.merge_chapters(payload.first_chapter_id, payload.second_chapter_id)
            container.uow.novels.add(novel)
            container.uow.commit()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _present_detail(novel)


@router.patch("/novels/{novel_id}/chapters/reorder", response_model=NovelDetailResponse)
def reorder_chapters(
    novel_id: str,
    payload: ReorderChaptersRequest,
    container: Container = Depends(get_container),
) -> NovelDetailResponse:
    novel = _require_novel(container, novel_id)
    try:
        with container.uow:
            novel.reorder_chapters(payload.ordered_chapter_ids)
            container.uow.novels.add(novel)
            container.uow.commit()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _present_detail(novel)


# -- 小说分析（M-A2，用户手动发起）---------------------------------------

def _present_analysis(analysis: NovelAnalysis) -> NovelAnalysisResponse:
    dims = [
        DimensionResultResponse(
            dimension=str(result.dimension),
            label=DIMENSION_LABELS[result.dimension],
            status=str(result.status),
            payload=result.payload,
            error=result.error,
        )
        for result in analysis.dimensions.values()
    ]
    return NovelAnalysisResponse(
        novel_id=analysis.novel_id,
        is_complete=analysis.is_complete,
        dimensions=dims,
    )


def _parse_dimensions(raw: list[str]) -> list[AnalysisDimension]:
    parsed: list[AnalysisDimension] = []
    for value in raw:
        try:
            parsed.append(AnalysisDimension(value))
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"unknown analysis dimension: {value}",
            ) from exc
    return parsed


@router.get("/llm/providers", response_model=list[LLMProviderResponse])
def list_llm_providers(
    container: Container = Depends(get_container),
) -> list[LLMProviderResponse]:
    """列出已配置可用的文本大模型供应商，供分析选择模型。"""
    return [
        LLMProviderResponse(
            provider_id=p.provider_id,
            name=p.name,
            default_model=p.default_model,
            models_listable=p.models_listable,
        )
        for p in container.llm_provider_factory.list_providers()
    ]


@router.get("/llm/providers/{provider_id}/models", response_model=LLMModelsResponse)
def list_llm_models(
    provider_id: str,
    container: Container = Depends(get_container),
) -> LLMModelsResponse:
    """列出指定供应商可选模型 id（仅 OpenAI 兼容 /models 可列举，否则为空）。"""
    factory = container.llm_provider_factory
    if not factory.is_configured(provider_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"llm provider not configured: {provider_id}",
        )
    try:
        models = factory.list_models(provider_id)
    except Exception as exc:  # noqa: BLE001 - 上游失败转 502
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"failed to list models: {exc}",
        ) from exc
    return LLMModelsResponse(provider_id=provider_id, models=models)


@router.post("/novels/{novel_id}/analyze", response_model=NovelAnalysisResponse)
def analyze_novel(
    novel_id: str,
    payload: AnalyzeNovelRequest,
    container: Container = Depends(get_container),
) -> NovelAnalysisResponse:
    novel = _require_novel(container, novel_id)
    dimensions = _parse_dimensions(payload.dimensions) or None

    # 指定了供应商则用真实 LLM 分析器；否则回退容器默认分析器。
    analyzer = None
    if payload.provider_id:
        try:
            analyzer = container.build_novel_analyzer(
                payload.provider_id, payload.model_id or None
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc

    with container.uow:
        analysis = container.novel_analysis_service.analyze(
            novel, dimensions, analyzer=analyzer
        )
        container.uow.novels.add(novel)
        container.uow.commit()
    return _present_analysis(analysis)


def _present_job(job) -> AnalysisJobResponse:
    return AnalysisJobResponse(
        job_id=job.job_id,
        novel_id=job.novel_id,
        status=str(job.status),
        total=job.total,
        completed=job.completed,
        error=job.error,
    )


@router.post(
    "/novels/{novel_id}/analysis/jobs",
    response_model=AnalysisJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_analysis_job(
    novel_id: str,
    payload: AnalyzeNovelRequest,
    container: Container = Depends(get_container),
) -> AnalysisJobResponse:
    """发起异步全维度/子集分析任务，立即返回 job_id 供前端轮询。

    长篇小说全维度分析耗时可达分钟级，改为后台任务执行，避免 HTTP/前端超时。
    """
    novel = _require_novel(container, novel_id)
    dimensions = _parse_dimensions(payload.dimensions) or None

    # 选定了供应商：先校验配置并捕获显式错误，给前端清晰的 400。
    if payload.provider_id and not container.llm_provider_factory.is_configured(
        payload.provider_id
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"llm provider not configured: {payload.provider_id}",
        )

    def _build_analyzer():
        if not payload.provider_id:
            return None
        return container.build_novel_analyzer(
            payload.provider_id, payload.model_id or None
        )

    job = container.analysis_job_manager.start(novel, dimensions, _build_analyzer)
    return _present_job(job)


@router.get(
    "/novels/{novel_id}/analysis/jobs/{job_id}",
    response_model=AnalysisJobResponse,
)
def get_analysis_job(
    novel_id: str,
    job_id: str,
    container: Container = Depends(get_container),
) -> AnalysisJobResponse:
    """查询异步分析任务状态（前端轮询）。完成后再拉 /analysis 取完整结果。"""
    _require_novel(container, novel_id)
    job = container.analysis_job_manager.get(job_id)
    if job is None or job.novel_id != novel_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="analysis job not found"
        )
    return _present_job(job)


@router.get("/novels/{novel_id}/analysis", response_model=NovelAnalysisResponse)
def get_novel_analysis(
    novel_id: str, container: Container = Depends(get_container)
) -> NovelAnalysisResponse:
    _require_novel(container, novel_id)
    analysis = container.novel_analysis_service.get_report(novel_id)
    if analysis is None:
        return NovelAnalysisResponse(novel_id=novel_id, is_complete=False, dimensions=[])
    return _present_analysis(analysis)


# -- 小说知识库（M-A3，手动入库，独立于漫剧知识库）------------------

@router.post(
    "/novels/{novel_id}/knowledge/index",
    response_model=IndexNovelKnowledgeResponse,
)
def index_novel_knowledge(
    novel_id: str,
    payload: IndexNovelKnowledgeRequest,
    container: Container = Depends(get_container),
) -> IndexNovelKnowledgeResponse:
    novel = _require_novel(container, novel_id)
    with container.uow:
        count = container.novel_knowledge_service.index(novel, payload.chunk_strategy)
        container.uow.novels.add(novel)
        container.uow.commit()
    return IndexNovelKnowledgeResponse(
        novel_id=novel.id,
        chunk_count=count,
        knowledge_status=str(novel.knowledge_status),
    )


def _present_index_job(job) -> IndexJobResponse:
    return IndexJobResponse(
        job_id=job.job_id,
        novel_id=job.novel_id,
        status=str(job.status),
        total=job.total,
        completed=job.completed,
        chunk_count=job.chunk_count,
        error=job.error,
    )


@router.post(
    "/novels/{novel_id}/knowledge/index/jobs",
    response_model=IndexJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_index_job(
    novel_id: str,
    payload: IndexNovelKnowledgeRequest,
    container: Container = Depends(get_container),
) -> IndexJobResponse:
    """发起异步知识库入库任务，立即返回任务快照（202）。

    长篇小说逐块向量化+写入耗时分钟级，同步入库会超时。任务在后台线程执行，
    前端轮询 ``/novels/{novel_id}/knowledge/index/jobs/{job_id}`` 获取按章节进度。
    """
    novel = _require_novel(container, novel_id)
    job = container.novel_index_job_manager.start(
        novel=novel,
        chunk_strategy=payload.chunk_strategy,
        service_builder=lambda: container.novel_knowledge_service,
    )
    return _present_index_job(job)


@router.get(
    "/novels/{novel_id}/knowledge/index/jobs/{job_id}",
    response_model=IndexJobResponse,
)
def get_index_job(
    novel_id: str,
    job_id: str,
    container: Container = Depends(get_container),
) -> IndexJobResponse:
    """查询异步知识库入库任务状态（前端轮询进度条）。"""
    job = container.novel_index_job_manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="index job not found")
    return _present_index_job(job)


@router.post(
    "/novels/{novel_id}/knowledge/search",
    response_model=list[NovelKnowledgeHitResponse],
)
def search_novel_knowledge(
    novel_id: str,
    payload: SearchNovelKnowledgeRequest,
    container: Container = Depends(get_container),
) -> list[NovelKnowledgeHitResponse]:
    _require_novel(container, novel_id)
    hits = container.novel_knowledge_service.search(
        novel_id, payload.query, payload.top_k
    )
    return [
        NovelKnowledgeHitResponse(
            chunk_id=h.chunk_id,
            chapter_number=h.chapter_number,
            chapter_title=h.chapter_title,
            snippet=h.snippet,
            score=h.score,
        )
        for h in hits
    ]


def _sse_frame(event: str, data: dict) -> str:
    """组装一帧具名 SSE 事件：event 行 + data 行（JSON）。"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/novels/{novel_id}/knowledge/ask")
def ask_novel_knowledge(
    novel_id: str,
    payload: AskNovelKnowledgeRequest,
    container: Container = Depends(get_container),
) -> StreamingResponse:
    """小说知识库 RAG 流式问答（SSE）。

    检索原著相关片段 → 拼接上下文 → 用选定文本供应商流式生成回答。
    事件帧：``sources``（检索来源）、``delta``（增量文本）、``done``、``error``。
    未配置任何文本供应商时返回 400，避免前端空等。
    """
    _require_novel(container, novel_id)
    factory = container.llm_provider_factory

    # 解析供应商与模型：显式优先，否则回退默认供应商。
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

    gateway = factory.build_gateway(provider_id)
    if not hasattr(gateway, "stream"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"provider does not support streaming: {provider_id}",
        )
    model_id = factory.resolve_model(provider_id, payload.model_id or None)

    qa_service = container.novel_knowledge_qa_service

    def _generate():
        for event in qa_service.ask_stream(
            novel_id=novel_id,
            question=payload.question,
            gateway=gateway,
            provider_id=provider_id,
            model_id=model_id,
            top_k=payload.top_k,
        ):
            if event.type == "sources":
                hits = event.sources or ()
                yield _sse_frame(
                    "sources",
                    {
                        "hits": [
                            {
                                "chunk_id": h.chunk_id,
                                "chapter_number": h.chapter_number,
                                "chapter_title": h.chapter_title,
                                "snippet": h.snippet,
                                "score": h.score,
                            }
                            for h in hits
                        ]
                    },
                )
            elif event.type == "delta":
                yield _sse_frame("delta", {"text": event.text or ""})
            elif event.type == "error":
                yield _sse_frame("error", {"message": event.message or "未知错误"})
            elif event.type == "done":
                yield _sse_frame("done", {})

    return StreamingResponse(_generate(), media_type="text/event-stream")
