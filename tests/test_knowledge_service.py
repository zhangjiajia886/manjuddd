import pytest

from manju.application.knowledge.ingestion_ports import (
    FakeTextEmbedder,
    FakeTextExtractor,
    ParagraphChunker,
)
from manju.application.knowledge.ingestion_service import KnowledgeIngestionService
from manju.application.knowledge.retrieval_service import KnowledgeRetrievalService
from manju.application.vector_index import VectorIndex
from manju.domain.knowledge import DocumentType, KnowledgePolicy, KnowledgeTag
from manju.infrastructure.vector_index_adapter import InMemoryVectorIndex


def _build_services() -> tuple[KnowledgeIngestionService, KnowledgeRetrievalService, VectorIndex]:
    embedder = FakeTextEmbedder(dim=16)
    index = InMemoryVectorIndex()
    ingestion = KnowledgeIngestionService(
        extractor=FakeTextExtractor(),
        chunker=ParagraphChunker(max_chars=200),
        embedder=embedder,
        vector_index=index,
    )
    retrieval = KnowledgeRetrievalService(embedder=embedder, vector_index=index)
    return ingestion, retrieval, index


_DOC = (
    "前 3 秒必须抛出强冲突钩子\n\n"
    "第一集结尾要留下悬念反转\n\n"
    "爽点节奏每 30 秒一个递进"
).encode("utf-8")


def test_ingest_creates_draft_source_with_chunks() -> None:
    ingestion, _, index = _build_services()

    source = ingestion.ingest(
        title="爽剧节奏手册",
        doc_type=DocumentType.MARKDOWN,
        raw=_DOC,
        tags=(KnowledgeTag(name="节奏"),),
    )

    assert source.status.value == "draft"
    assert len(source.chunks) == 3
    # 每个块都绑定了向量引用
    assert all(c.embedding is not None for c in source.chunks)


def test_ingest_rejects_empty_document() -> None:
    ingestion, _, _ = _build_services()
    with pytest.raises(ValueError, match="no chunks"):
        ingestion.ingest(title="空", doc_type=DocumentType.TXT, raw=b"   ")


def test_unapproved_knowledge_is_not_retrievable() -> None:
    ingestion, retrieval, _ = _build_services()
    source = ingestion.ingest(
        title="爽剧节奏手册", doc_type=DocumentType.MARKDOWN, raw=_DOC,
        tags=(KnowledgeTag(name="节奏"),),
    )
    policy = KnowledgePolicy.create(stage_name="storyboard")

    citations = retrieval.search(policy, query="开场钩子", sources=[source])

    # 未审核来源在 approved_only 策略下不可见
    assert citations == []


def test_approved_knowledge_is_retrievable() -> None:
    ingestion, retrieval, _ = _build_services()
    source = ingestion.ingest(
        title="爽剧节奏手册", doc_type=DocumentType.MARKDOWN, raw=_DOC,
        tags=(KnowledgeTag(name="节奏"),),
    )
    source.submit_for_review()
    source.approve()
    policy = KnowledgePolicy.create(stage_name="storyboard", top_k=3)

    citations = retrieval.search(policy, query="前 3 秒 钩子", sources=[source])

    assert len(citations) > 0
    assert all(c.source_id == source.id for c in citations)


def test_tag_filter_excludes_non_matching_chunks() -> None:
    ingestion, retrieval, _ = _build_services()
    source = ingestion.ingest(
        title="爽剧节奏手册", doc_type=DocumentType.MARKDOWN, raw=_DOC,
        tags=(KnowledgeTag(name="节奏"),),
    )
    source.submit_for_review()
    source.approve()
    # 策略要求一个来源不具备的标签 -> 全部被过滤
    policy = KnowledgePolicy.create(
        stage_name="storyboard", allowed_tags=(KnowledgeTag(name="角色"),)
    )

    citations = retrieval.search(policy, query="钩子", sources=[source])
    assert citations == []


def test_top_k_limits_results() -> None:
    ingestion, retrieval, _ = _build_services()
    source = ingestion.ingest(
        title="爽剧节奏手册", doc_type=DocumentType.MARKDOWN, raw=_DOC,
        tags=(KnowledgeTag(name="节奏"),),
    )
    source.submit_for_review()
    source.approve()
    policy = KnowledgePolicy.create(stage_name="storyboard", top_k=1)

    citations = retrieval.search(policy, query="钩子 节奏 悬念", sources=[source])
    assert len(citations) <= 1


def test_search_and_record_produces_usage() -> None:
    ingestion, retrieval, _ = _build_services()
    source = ingestion.ingest(
        title="爽剧节奏手册", doc_type=DocumentType.MARKDOWN, raw=_DOC,
        tags=(KnowledgeTag(name="节奏"),),
    )
    source.submit_for_review()
    source.approve()
    policy = KnowledgePolicy.create(stage_name="storyboard")

    usage = retrieval.search_and_record(
        policy, query="前 3 秒 钩子", sources=[source], stage_run_id="sr-1"
    )

    assert usage.stage_run_id == "sr-1"
    assert usage.policy_id == policy.id
    assert usage.query == "前 3 秒 钩子"
    assert len(usage.citations) > 0
