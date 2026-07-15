"""KnowledgeSource 聚合持久化往返测试。

钉死并防回归:之前 SQLAlchemyKnowledgeSourceRepository 用 json.dumps(vars(source))
无法序列化 dataclass(tags/chunks/embedding),且 add 用 if not existing 无法更新。
本测试验证显式 _to_dict/_from_dict 映射 + upsert 正确,且能完整重建聚合。
"""
from manju.domain.knowledge import (
    DocumentType,
    KnowledgeEmbedding,
    KnowledgeSource,
    KnowledgeTag,
    ReviewStatus,
)
from manju.infrastructure.database import Base, build_engine, build_session_factory
from manju.infrastructure.sqlalchemy_uow import SQLAlchemyUnitOfWork


def build_uow() -> SQLAlchemyUnitOfWork:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    return SQLAlchemyUnitOfWork(build_session_factory(engine))


def test_knowledge_source_round_trip_with_chunks_and_tags() -> None:
    uow = build_uow()
    source = KnowledgeSource.create(
        title="爽剧节奏手册",
        doc_type=DocumentType.MARKDOWN,
        tags=(KnowledgeTag(name="节奏"),),
    )
    chunk = source.add_chunk("开场十秒要给冲突钩子", tags=(KnowledgeTag(name="节奏"),))
    chunk.attach_embedding(KnowledgeEmbedding(vector_id=chunk.id, model="m1", dim=16))
    with uow:
        uow.knowledge_sources.add(source)
        uow.commit()
    with uow:
        got = uow.knowledge_sources.get(source.id)
        assert isinstance(got, KnowledgeSource)
        assert got.title == "爽剧节奏手册"
        assert got.doc_type == DocumentType.MARKDOWN
        assert got.status == ReviewStatus.DRAFT
        assert {t.name for t in got.tags} == {"节奏"}
        assert len(got.chunks) == 1
        c = got.chunks[0]
        assert c.text == "开场十秒要给冲突钩子"
        assert c.index == 0
        assert c.source_id == source.id
        assert {t.name for t in c.tags} == {"节奏"}
        assert c.embedding is not None
        assert c.embedding.vector_id == chunk.id
        assert c.embedding.model == "m1"
        assert c.embedding.dim == 16


def test_knowledge_source_upsert_updates_status() -> None:
    """approve 后再 add，取回必须是 APPROVED（验证 upsert 而非 if-not-existing）。"""
    uow = build_uow()
    source = KnowledgeSource.create(title="可靠资料", doc_type=DocumentType.TXT)
    source.add_chunk("一些内容")
    with uow:
        uow.knowledge_sources.add(source)
        uow.commit()
    source.submit_for_review()
    source.approve()
    with uow:
        uow.knowledge_sources.add(source)
        uow.commit()
    with uow:
        got = uow.knowledge_sources.get(source.id)
        assert got.status == ReviewStatus.APPROVED
        assert got.is_approved is True


def test_knowledge_source_get_missing_returns_none() -> None:
    uow = build_uow()
    with uow:
        assert uow.knowledge_sources.get("nope") is None
