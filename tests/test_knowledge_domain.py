import pytest

from manju.domain.knowledge import (
    DocumentType,
    KnowledgeCitation,
    KnowledgeEmbedding,
    KnowledgePolicy,
    KnowledgeReview,
    KnowledgeSource,
    KnowledgeTag,
    KnowledgeUsage,
    ReviewStatus,
)


def _draft_source() -> KnowledgeSource:
    return KnowledgeSource.create(
        title="爽剧节奏手册",
        doc_type=DocumentType.MARKDOWN,
        tags=(KnowledgeTag(name="节奏"),),
    )


def test_tag_is_normalized() -> None:
    assert KnowledgeTag(name="  Pacing ").name == "pacing"


def test_tag_requires_name() -> None:
    with pytest.raises(ValueError, match="name is required"):
        KnowledgeTag(name="   ")


def test_add_chunk_assigns_sequential_index() -> None:
    source = _draft_source()

    c0 = source.add_chunk("3 秒一个钩子")
    c1 = source.add_chunk("前 5 秒定生死")

    assert c0.index == 0
    assert c1.index == 1
    assert c0.source_id == source.id
    # 未显式给标签时继承来源标签
    assert c0.tag_names() == {"节奏"}


def test_chunk_requires_text() -> None:
    source = _draft_source()
    with pytest.raises(ValueError, match="text is required"):
        source.add_chunk("   ")


def test_chunk_matches_required_tags() -> None:
    source = _draft_source()
    chunk = source.add_chunk("钩子设计", tags=(KnowledgeTag(name="hook"), KnowledgeTag(name="开场")))

    assert chunk.matches_tags({"hook"}) is True
    assert chunk.matches_tags({"hook", "开场"}) is True
    assert chunk.matches_tags({"hook", "结尾"}) is False
    assert chunk.matches_tags(set()) is True


def test_review_lifecycle_approve() -> None:
    source = _draft_source()
    source.add_chunk("内容")

    source.submit_for_review()
    assert source.status == ReviewStatus.UNDER_REVIEW

    source.approve()
    assert source.status == ReviewStatus.APPROVED
    assert source.is_approved is True


def test_cannot_submit_without_chunks() -> None:
    source = _draft_source()
    with pytest.raises(ValueError, match="without chunks"):
        source.submit_for_review()


def test_cannot_add_chunk_after_submit() -> None:
    source = _draft_source()
    source.add_chunk("内容")
    source.submit_for_review()

    with pytest.raises(ValueError, match="Only draft"):
        source.add_chunk("更多内容")


def test_reject_returns_rejected_status() -> None:
    source = _draft_source()
    source.add_chunk("内容")
    source.submit_for_review()

    source.reject()
    assert source.status == ReviewStatus.REJECTED


def test_approve_requires_under_review() -> None:
    source = _draft_source()
    source.add_chunk("内容")
    with pytest.raises(ValueError, match="Only under-review"):
        source.approve()


def test_attach_embedding_to_chunk() -> None:
    source = _draft_source()
    chunk = source.add_chunk("内容")
    embedding = KnowledgeEmbedding(vector_id="vec-1", model="bge", dim=1024)

    chunk.attach_embedding(embedding)
    assert chunk.embedding is embedding


def test_embedding_validates_dim() -> None:
    with pytest.raises(ValueError, match="dim must be positive"):
        KnowledgeEmbedding(vector_id="v", model="bge", dim=0)


def test_policy_defaults_to_approved_only() -> None:
    policy = KnowledgePolicy.create(stage_name="storyboard", allowed_tags=(KnowledgeTag(name="节奏"),))
    assert policy.approved_only is True
    assert policy.top_k == 5
    assert policy.required_tag_names() == {"节奏"}


def test_policy_validates_top_k() -> None:
    with pytest.raises(ValueError, match="top_k must be positive"):
        KnowledgePolicy.create(stage_name="storyboard", top_k=0)


def test_citation_from_chunk() -> None:
    source = _draft_source()
    chunk = source.add_chunk("钩子设计")
    citation = KnowledgeCitation.from_chunk(chunk, score=0.92)

    assert citation.source_id == source.id
    assert citation.chunk_id == chunk.id
    assert citation.snippet == "钩子设计"
    assert citation.score == 0.92


def test_usage_records_citations() -> None:
    source = _draft_source()
    chunk = source.add_chunk("钩子设计")
    citation = KnowledgeCitation.from_chunk(chunk, score=0.92)

    usage = KnowledgeUsage.record(
        stage_run_id="sr-1", policy_id="kp-1", query="如何设计开场钩子",
        citations=(citation,),
    )

    assert usage.stage_run_id == "sr-1"
    assert usage.citations[0].chunk_id == chunk.id
    assert usage.created_at is not None


def test_review_decision_must_be_terminal() -> None:
    with pytest.raises(ValueError, match="approved or rejected"):
        KnowledgeReview.record(source_id="s-1", reviewer_id="r-1", decision=ReviewStatus.DRAFT)
