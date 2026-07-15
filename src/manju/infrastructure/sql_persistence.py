"""小说域持久化层（上传 / 分析 / 知识库入库），基于 SQLAlchemy Core。

设计目标：让「上传小说、分析报告、知识库向量」三类数据在进程重启后不丢失，
且后端可由连接 URL 自由切换——配置 MySQL 走 MySQL，未配置则回退本地 SQLite 文件，
一套代码两种后端，无需改动调用方。

与既有内存实现保持**完全相同的方法签名**，可在 Container 中直接替换：
- :class:`SqlNovelRepository` 实现 ``NovelRepository``（add / get / list_all）。
- :class:`SqlNovelAnalysisRepository` 实现分析报告仓储（add / get）。
- :class:`SqlVectorIndex` 实现 ``VectorIndex``（upsert / search）。

存储策略：三类数据均以「主键 + JSON 文本」整体存取，避免为 JSON 字段在不同后端
（MySQL/SQLite）间处理方言差异；向量以 JSON 数组落库，检索时载入算余弦相似度。
线程安全：分析任务在后台线程执行，引擎连接池天然支持多线程，写操作各自短事务提交。
"""
from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy import (
    Engine,
    MetaData,
    String,
    Table,
    Column,
    Text,
    create_engine,
    delete,
    insert,
    select,
    update,
)
from sqlalchemy.dialects.mysql import LONGTEXT

from manju.application.vector_index import VectorHit, VectorRecord
from manju.domain.novel import (
    AnalysisStatus,
    KnowledgeStatus,
    Novel,
    NovelChapter,
    NovelSummary,
)
from manju.domain.novel_analysis import (
    AnalysisDimension,
    DimensionResult,
    DimensionStatus,
    NovelAnalysis,
)
from manju.infrastructure.vector_index_adapter import _cosine

# 长文本列：MySQL 用 LONGTEXT（小说全文/向量可超 64KB），其它方言回退 Text。
_LongText = Text().with_variant(LONGTEXT(), "mysql")


def _build_metadata(table_prefix: str) -> tuple[MetaData, Table, Table, Table]:
    """按表前缀构建独立 MetaData 与三张表定义（与现有 ORM 表前缀一致）。"""
    metadata = MetaData()
    novels = Table(
        f"{table_prefix}novels",
        metadata,
        Column("id", String(64), primary_key=True),
        Column("data", _LongText, nullable=False),
        # 冗余轻量摘要（标题/作者/章节数/字数/状态）：列表页只读此列，
        # 避免为渲染列表载入整本正文（data 可达数 MB）。
        Column("summary", Text, nullable=True),
    )
    analyses = Table(
        f"{table_prefix}novel_analyses",
        metadata,
        Column("novel_id", String(64), primary_key=True),
        Column("data", _LongText, nullable=False),
    )
    vectors = Table(
        f"{table_prefix}novel_vectors",
        metadata,
        Column("collection", String(128), primary_key=True),
        Column("id", String(128), primary_key=True),
        Column("vector", _LongText, nullable=False),
        Column("metadata", _LongText, nullable=True),
    )
    return metadata, novels, analyses, vectors


class SqlStore:
    """持有 SQLAlchemy 引擎与三张表定义，建表 + 供仓储复用。

    一个进程共享一个 store（一个引擎 + 连接池），三个仓储复用它。
    """

    def __init__(
        self,
        database_url: str,
        table_prefix: str = "ddd_",
        echo: bool = False,
        create_tables: bool | None = None,
    ) -> None:
        connect_args: dict = {}
        engine_kwargs: dict = {"echo": echo, "future": True}
        is_sqlite = database_url.startswith("sqlite")
        if is_sqlite:
            connect_args["check_same_thread"] = False
        else:
            engine_kwargs.update(pool_pre_ping=True, pool_recycle=3600)
        self.engine: Engine = create_engine(
            database_url, connect_args=connect_args, **engine_kwargs
        )
        (
            self._metadata,
            self.novels,
            self.analyses,
            self.vectors,
        ) = _build_metadata(table_prefix)
        # 建表策略：SQLite 兜底（本地/测试）自动建表，零运维；MySQL 等正式后端默认
        # 交给 alembic 迁移统一管理，避免两套建表机制争抢。可用 create_tables 显式覆盖。
        should_create = is_sqlite if create_tables is None else create_tables
        if should_create:
            self._metadata.create_all(self.engine)

    def dispose(self) -> None:
        self.engine.dispose()


# -- 序列化 / 反序列化 -------------------------------------------------------


def _novel_to_dict(novel: Novel) -> dict:
    return {
        "id": novel.id,
        "title": novel.title,
        "author": novel.author,
        "analysis_status": str(novel.analysis_status),
        "knowledge_status": str(novel.knowledge_status),
        "created_at": novel.created_at.isoformat() if novel.created_at else None,
        "genre": novel.genre,
        "tags": list(novel.tags),
        "description": novel.description,
        "chapters": [
            {
                "id": c.id,
                "chapter_number": c.chapter_number,
                "title": c.title,
                "content": c.content,
            }
            for c in novel.chapters
        ],
    }


def _novel_from_dict(data: dict) -> Novel:
    created_raw = data.get("created_at")
    return Novel(
        id=data["id"],
        title=data["title"],
        author=data.get("author", ""),
        chapters=[
            NovelChapter(
                id=c["id"],
                chapter_number=c["chapter_number"],
                title=c["title"],
                content=c["content"],
            )
            for c in data.get("chapters", [])
        ],
        analysis_status=AnalysisStatus(data["analysis_status"]),
        knowledge_status=KnowledgeStatus(data["knowledge_status"]),
        created_at=datetime.fromisoformat(created_raw) if created_raw else None,
        genre=data.get("genre", ""),
        tags=list(data.get("tags", []) or []),
        description=data.get("description", ""),
    )


def _summary_to_dict(novel: Novel) -> dict:
    """轻量摘要：列表页所需字段，不含章节正文。"""
    return {
        "id": novel.id,
        "title": novel.title,
        "author": novel.author,
        "chapter_count": novel.chapter_count,
        "word_count": novel.word_count,
        "analysis_status": str(novel.analysis_status),
        "knowledge_status": str(novel.knowledge_status),
        "created_at": novel.created_at.isoformat() if novel.created_at else None,
        "genre": novel.genre,
        "tags": list(novel.tags),
        "description": novel.description,
    }


def _summary_from_dict(data: dict) -> NovelSummary:
    created_raw = data.get("created_at")
    return NovelSummary(
        id=data["id"],
        title=data["title"],
        author=data.get("author", ""),
        chapter_count=data.get("chapter_count", 0),
        word_count=data.get("word_count", 0),
        analysis_status=AnalysisStatus(data["analysis_status"]),
        knowledge_status=KnowledgeStatus(data["knowledge_status"]),
        created_at=datetime.fromisoformat(created_raw) if created_raw else None,
        genre=data.get("genre", ""),
        tags=list(data.get("tags", []) or []),
        description=data.get("description", ""),
    )


def _analysis_to_dict(analysis: NovelAnalysis) -> dict:
    return {
        "novel_id": analysis.novel_id,
        "dimensions": {
            str(dim): {
                "dimension": str(result.dimension),
                "status": str(result.status),
                "payload": result.payload,
                "error": result.error,
                "generated_at": (
                    result.generated_at.isoformat() if result.generated_at else None
                ),
            }
            for dim, result in analysis.dimensions.items()
        },
    }


def _analysis_from_dict(data: dict) -> NovelAnalysis:
    analysis = NovelAnalysis(novel_id=data["novel_id"])
    for raw in data.get("dimensions", {}).values():
        generated_raw = raw.get("generated_at")
        analysis.upsert(
            DimensionResult(
                dimension=AnalysisDimension(raw["dimension"]),
                status=DimensionStatus(raw["status"]),
                payload=raw.get("payload", {}) or {},
                error=raw.get("error", ""),
                generated_at=(
                    datetime.fromisoformat(generated_raw) if generated_raw else None
                ),
            )
        )
    return analysis


def _upsert(engine: Engine, table: Table, key_cols: dict, value_cols: dict) -> None:
    """方言无关的 upsert：存在则 update，否则 insert（短事务提交）。"""
    where = [table.c[name] == val for name, val in key_cols.items()]
    with engine.begin() as conn:
        existing = conn.execute(select(table.c[next(iter(key_cols))]).where(*where)).first()
        if existing is None:
            conn.execute(insert(table).values(**key_cols, **value_cols))
        else:
            conn.execute(update(table).where(*where).values(**value_cols))


# -- 仓储实现 ---------------------------------------------------------------


class SqlNovelRepository:
    """小说仓储的 SQL 实现（JSON 整体存取，含章节与状态）。"""

    def __init__(self, store: SqlStore) -> None:
        self._store = store

    def add(self, novel: Novel) -> None:
        payload = json.dumps(_novel_to_dict(novel), ensure_ascii=False)
        summary = json.dumps(_summary_to_dict(novel), ensure_ascii=False)
        _upsert(
            self._store.engine,
            self._store.novels,
            {"id": novel.id},
            {"data": payload, "summary": summary},
        )

    def get(self, novel_id: str) -> Novel | None:
        t = self._store.novels
        with self._store.engine.connect() as conn:
            row = conn.execute(select(t.c.data).where(t.c.id == novel_id)).first()
        if row is None:
            return None
        return _novel_from_dict(json.loads(row[0]))

    def list_all(self) -> list[Novel]:
        t = self._store.novels
        with self._store.engine.connect() as conn:
            rows = conn.execute(select(t.c.data)).fetchall()
        return [_novel_from_dict(json.loads(r[0])) for r in rows]

    def list_summaries(self) -> list[NovelSummary]:
        """列表读：只查轻量 summary 列，不载入 data 全文（避免拉数 MB 正文）。

        旧数据 summary 可能为空（迁移前写入），此时回退解析 data 兜底，保证不丢行。
        """
        t = self._store.novels
        with self._store.engine.connect() as conn:
            rows = conn.execute(select(t.c.summary, t.c.data)).fetchall()
        summaries: list[NovelSummary] = []
        for summary_json, data_json in rows:
            if summary_json:
                summaries.append(_summary_from_dict(json.loads(summary_json)))
            else:
                summaries.append(NovelSummary.from_novel(_novel_from_dict(json.loads(data_json))))
        return summaries

    def delete(self, novel_id: str) -> None:
        t = self._store.novels
        with self._store.engine.begin() as conn:
            conn.execute(delete(t).where(t.c.id == novel_id))


class SqlNovelAnalysisRepository:
    """分析报告仓储的 SQL 实现（按 novel_id upsert 整份报告）。"""

    def __init__(self, store: SqlStore) -> None:
        self._store = store

    def add(self, analysis: NovelAnalysis) -> None:
        payload = json.dumps(_analysis_to_dict(analysis), ensure_ascii=False)
        _upsert(
            self._store.engine,
            self._store.analyses,
            {"novel_id": analysis.novel_id},
            {"data": payload},
        )

    def get(self, novel_id: str) -> NovelAnalysis | None:
        t = self._store.analyses
        with self._store.engine.connect() as conn:
            row = conn.execute(select(t.c.data).where(t.c.novel_id == novel_id)).first()
        if row is None:
            return None
        return _analysis_from_dict(json.loads(row[0]))

    def delete(self, novel_id: str) -> None:
        t = self._store.analyses
        with self._store.engine.begin() as conn:
            conn.execute(delete(t).where(t.c.novel_id == novel_id))


class SqlVectorIndex:
    """向量索引的 SQL 实现：向量以 JSON 数组落库，检索时载入算余弦相似度。

    与 ``InMemoryVectorIndex`` 行为一致（按集合命名空间隔离、余弦排序 top-k），
    差别仅在于向量持久化到数据库，进程重启后无需重新入库。
    """

    def __init__(self, store: SqlStore) -> None:
        self._store = store

    def upsert(self, collection: str, records: list[VectorRecord]) -> int:
        """批量写入向量（单事务）。

        小说入库可达上万块，逐条 select+commit（每条一个事务）会让整体耗时
        数十秒乃至超时。这里在一个事务内「先删后插」：按 (collection, id) 删除
        已存在记录，再批量 insert，把上万次往返压成两条语句 + 一次提交。
        """
        if not records:
            return 0
        t = self._store.vectors
        rows = [
            {
                "collection": collection,
                "id": record.id,
                "vector": json.dumps(list(record.vector)),
                "metadata": json.dumps(record.metadata or {}, ensure_ascii=False),
            }
            for record in records
        ]
        ids = [record.id for record in records]
        with self._store.engine.begin() as conn:
            conn.execute(
                delete(t).where(t.c.collection == collection, t.c.id.in_(ids))
            )
            conn.execute(insert(t), rows)
        return len(records)

    def search(
        self,
        collection: str,
        query_vector: tuple[float, ...],
        top_k: int = 5,
    ) -> list[VectorHit]:
        t = self._store.vectors
        with self._store.engine.connect() as conn:
            rows = conn.execute(
                select(t.c.id, t.c.vector, t.c.metadata).where(t.c.collection == collection)
            ).fetchall()
        hits: list[VectorHit] = []
        for row in rows:
            vector = tuple(json.loads(row[1]))
            metadata = json.loads(row[2]) if row[2] else {}
            hits.append(
                VectorHit(id=row[0], score=_cosine(query_vector, vector), metadata=metadata)
            )
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[: max(top_k, 0)]

    def delete_collection(self, collection: str) -> int:
        """删除整个集合的向量（小说删除时清理其知识库），返回删除数量。"""
        t = self._store.vectors
        with self._store.engine.begin() as conn:
            result = conn.execute(delete(t).where(t.c.collection == collection))
        return result.rowcount or 0


__all__ = [
    "SqlStore",
    "SqlNovelRepository",
    "SqlNovelAnalysisRepository",
    "SqlVectorIndex",
]
