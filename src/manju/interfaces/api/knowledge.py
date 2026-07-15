"""知识库相关 HTTP 端点：创建来源、入库、检索。

入库链路：创建 DRAFT 来源 → 入库内容（抽取/切块/嵌入）。检索受 KnowledgePolicy
约束，默认仅命中已审定来源。来源审核（submit/approve）通过 /approve 端点驱动，
使审定后的知识可被 approved_only 检索命中。
"""
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from manju.domain.knowledge import (
    DocumentType,
    KnowledgePolicy,
    KnowledgeSource,
    KnowledgeTag,
)
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    CitationResponse,
    CreateKnowledgeSourceRequest,
    IngestKnowledgeRequest,
    KnowledgeSearchRequest,
    KnowledgeSourceResponse,
)

router = APIRouter(tags=["knowledge"])


def _present_source(source: KnowledgeSource) -> KnowledgeSourceResponse:
    return KnowledgeSourceResponse(
        id=source.id,
        title=source.title,
        doc_type=str(source.doc_type),
        status=str(source.status),
        chunk_count=len(source.chunks),
    )


def _require_source(container: Container, source_id: str) -> KnowledgeSource:
    source = container.uow.knowledge_sources.get(source_id)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="knowledge source not found"
        )
    return source


def _parse_doc_type(value: str) -> DocumentType:
    try:
        return DocumentType(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"unsupported doc_type: {value}",
        ) from exc


_EXTENSION_DOC_TYPES: dict[str, DocumentType] = {
    "pdf": DocumentType.PDF,
    "doc": DocumentType.WORD,
    "docx": DocumentType.WORD,
    "md": DocumentType.MARKDOWN,
    "markdown": DocumentType.MARKDOWN,
    "txt": DocumentType.TXT,
}


def _doc_type_from_filename(filename: str | None) -> DocumentType:
    """按上传文件扩展名推断知识文档类型；未知扩展名拒绝。"""
    if not filename or "." not in filename:
        raise HTTPException(
            status_code=422, detail="filename with a supported extension is required"
        )
    ext = filename.rsplit(".", 1)[-1].lower()
    doc_type = _EXTENSION_DOC_TYPES.get(ext)
    if doc_type is None:
        raise HTTPException(
            status_code=422,
            detail=f"unsupported file extension: .{ext} (allowed: pdf/doc/docx/md/txt)",
        )
    return doc_type


@router.post(
    "/knowledge-sources",
    response_model=KnowledgeSourceResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_knowledge_source(
    payload: CreateKnowledgeSourceRequest,
    container: Container = Depends(get_container),
) -> KnowledgeSourceResponse:
    tags = tuple(KnowledgeTag(name=t) for t in payload.tags)
    source = KnowledgeSource.create(
        title=payload.title, doc_type=_parse_doc_type(payload.doc_type), tags=tags
    )
    with container.uow:
        container.uow.knowledge_sources.add(source)
        container.uow.commit()
    return _present_source(source)


@router.post(
    "/knowledge-sources/{source_id}/ingest", response_model=KnowledgeSourceResponse
)
def ingest_knowledge_source(
    source_id: str,
    payload: IngestKnowledgeRequest,
    container: Container = Depends(get_container),
) -> KnowledgeSourceResponse:
    source = _require_source(container, source_id)
    try:
        with container.uow:
            container.knowledge_ingestion_service.ingest_into(
                source, payload.content.encode("utf-8")
            )
            container.uow.knowledge_sources.add(source)
            container.uow.commit()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _present_source(source)


@router.post(
    "/knowledge-sources/upload",
    response_model=KnowledgeSourceResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_knowledge_source(
    file: UploadFile = File(...),
    container: Container = Depends(get_container),
) -> KnowledgeSourceResponse:
    """上传文档文件入库：按扩展名推断 PDF/Word/Markdown/TXT，抽取切块后建 DRAFT 来源。

    一步完成创建来源与内容入库；文档类型由文件名扩展名推断，标题取文件名。
    入库后来源处于 DRAFT，需经 /approve 审定后方可被 approved_only 检索命中。
    """
    doc_type = _doc_type_from_filename(file.filename)
    raw = file.file.read()
    if not raw:
        raise HTTPException(status_code=422, detail="uploaded file is empty")

    source = KnowledgeSource.create(title=file.filename, doc_type=doc_type)
    try:
        with container.uow:
            container.knowledge_ingestion_service.ingest_into(source, raw)
            container.uow.knowledge_sources.add(source)
            container.uow.commit()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _present_source(source)


@router.post(
    "/knowledge-sources/{source_id}/approve", response_model=KnowledgeSourceResponse
)
def approve_knowledge_source(
    source_id: str, container: Container = Depends(get_container)
) -> KnowledgeSourceResponse:
    source = _require_source(container, source_id)
    try:
        with container.uow:
            source.submit_for_review()
            source.approve()
            container.uow.knowledge_sources.add(source)
            container.uow.commit()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _present_source(source)


@router.post("/knowledge-search", response_model=list[CitationResponse])
def knowledge_search(
    payload: KnowledgeSearchRequest,
    container: Container = Depends(get_container),
) -> list[CitationResponse]:
    policy = KnowledgePolicy.create(
        stage_name=payload.stage_name,
        allowed_tags=tuple(KnowledgeTag(name=t) for t in payload.allowed_tags),
        approved_only=payload.approved_only,
        top_k=payload.top_k,
    )
    sources = [
        s
        for s in container.uow.knowledge_sources.list_all()
        if isinstance(s, KnowledgeSource)
    ]
    citations = container.knowledge_retrieval_service.search(policy, payload.query, sources)
    return [
        CitationResponse(
            source_id=c.source_id, chunk_id=c.chunk_id, snippet=c.snippet, score=c.score
        )
        for c in citations
    ]


@router.post("/knowledge-search/keyword", response_model=list[CitationResponse])
def knowledge_keyword_search(
    payload: KnowledgeSearchRequest,
    container: Container = Depends(get_container),
) -> list[CitationResponse]:
    """关键词检索：按 query 子串精确命中块文本，受同一 KnowledgePolicy 约束。"""
    policy = KnowledgePolicy.create(
        stage_name=payload.stage_name,
        allowed_tags=tuple(KnowledgeTag(name=t) for t in payload.allowed_tags),
        approved_only=payload.approved_only,
        top_k=payload.top_k,
    )
    sources = [
        s
        for s in container.uow.knowledge_sources.list_all()
        if isinstance(s, KnowledgeSource)
    ]
    citations = container.knowledge_retrieval_service.keyword_search(
        policy, payload.query, sources
    )
    return [
        CitationResponse(
            source_id=c.source_id, chunk_id=c.chunk_id, snippet=c.snippet, score=c.score
        )
        for c in citations
    ]
