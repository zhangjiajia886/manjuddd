"""小说域 ORM 仓储（上传 / 分析 / 知识库向量），统一到 SQLAlchemy ORM 栈。

把原 ``SqlStore`` 路径（独立引擎 + Core 短事务）收编进 ORM 栈，与创作域共享同一
``SQLAlchemyUnitOfWork`` 的线程局部 session，方法签名与 ``SqlNovelRepository`` /
``SqlNovelAnalysisRepository`` / ``SqlVectorIndex`` 完全一致，可在 Container 直接替换。

序列化复用 ``sql_persistence`` 中已验证的 to_dict/from_dict（JSON 整存范式不变），
仅把存取后端从 Core 短事务换成 ORM session，避免两套序列化逻辑漂移。
"""
from __future__ import annotations

import json

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from manju.application.vector_index import VectorHit, VectorRecord
from manju.domain.novel import Novel, NovelSummary
from manju.domain.novel_analysis import NovelAnalysis
from manju.infrastructure.orm_models import (
    NovelAnalysisORM,
    NovelORM,
    NovelVectorORM,
)
from manju.infrastructure.sql_persistence import (
    _analysis_from_dict,
    _analysis_to_dict,
    _novel_from_dict,
    _novel_to_dict,
    _summary_from_dict,
    _summary_to_dict,
)
from manju.infrastructure.vector_index_adapter import _cosine


class SQLAlchemyNovelRepository:
    """小说仓储的 ORM 实现（JSON 整体存取，含章节与状态）。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, novel: Novel) -> None:
        data = json.dumps(_novel_to_dict(novel), ensure_ascii=False)
        summary = json.dumps(_summary_to_dict(novel), ensure_ascii=False)
        existing = self._session.get(NovelORM, novel.id)
        if existing:
            existing.data = data
            existing.summary = summary
        else:
            self._session.add(NovelORM(id=novel.id, data=data, summary=summary))
        # 自动提交：与旧 SqlNovelRepository 的 engine.begin() 契约一致，支撑后台
        # 上传/入库线程的裸调用（无 with 块、不显式 commit）落库。
        self._session.commit()

    def get(self, novel_id: str) -> Novel | None:
        row = self._session.get(NovelORM, novel_id)
        return _novel_from_dict(json.loads(row.data)) if row else None

    def list_all(self) -> list[Novel]:
        rows = self._session.execute(select(NovelORM)).scalars().all()
        return [_novel_from_dict(json.loads(r.data)) for r in rows]

    def list_summaries(self) -> list[NovelSummary]:
        """列表读：只取轻量 summary 列；旧数据 summary 为空时回退解析 data 兜底。"""
        rows = self._session.execute(
            select(NovelORM.summary, NovelORM.data)
        ).all()
        summaries: list[NovelSummary] = []
        for summary_json, data_json in rows:
            if summary_json:
                summaries.append(_summary_from_dict(json.loads(summary_json)))
            else:
                summaries.append(
                    NovelSummary.from_novel(_novel_from_dict(json.loads(data_json)))
                )
        return summaries

    def delete(self, novel_id: str) -> None:
        row = self._session.get(NovelORM, novel_id)
        if row is not None:
            self._session.delete(row)
        self._session.commit()

    def remove_session(self) -> None:
        """释放当前线程的 session（后台任务线程结束调用）。

        ``self._session`` 在持久化态是 ``scoped_session`` 注册表，``remove()`` 仅释放
        当前线程的会话，不影响其它线程；下次访问自动重建。
        """
        remove = getattr(self._session, "remove", None)
        if callable(remove):
            remove()


class SQLAlchemyNovelAnalysisRepository:
    """分析报告仓储的 ORM 实现（按 novel_id 整存整份报告）。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, analysis: NovelAnalysis) -> None:
        data = json.dumps(_analysis_to_dict(analysis), ensure_ascii=False)
        existing = self._session.get(NovelAnalysisORM, analysis.novel_id)
        if existing:
            existing.data = data
        else:
            self._session.add(
                NovelAnalysisORM(novel_id=analysis.novel_id, data=data)
            )
        self._session.commit()

    def get(self, novel_id: str) -> NovelAnalysis | None:
        row = self._session.get(NovelAnalysisORM, novel_id)
        return _analysis_from_dict(json.loads(row.data)) if row else None

    def delete(self, novel_id: str) -> None:
        row = self._session.get(NovelAnalysisORM, novel_id)
        if row is not None:
            self._session.delete(row)
        self._session.commit()

    def remove_session(self) -> None:
        """释放当前线程的 session（后台分析任务线程结束调用）。"""
        remove = getattr(self._session, "remove", None)
        if callable(remove):
            remove()


class SQLAlchemyVectorIndex:
    """小说向量索引的 ORM 实现：向量以 JSON 数组落库，检索时载入算余弦相似度。

    行为与 ``SqlVectorIndex`` / ``InMemoryVectorIndex`` 一致（按集合命名空间隔离、
    余弦排序 top-k）。写入采用「先删后插」批量压缩往返；与所属 session 同事务，
    由 UnitOfWork.commit 统一提交。
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert(self, collection: str, records: list[VectorRecord]) -> int:
        if not records:
            return 0
        ids = [record.id for record in records]
        self._session.execute(
            delete(NovelVectorORM).where(
                NovelVectorORM.collection == collection,
                NovelVectorORM.id.in_(ids),
            )
        )
        self._session.add_all(
            [
                NovelVectorORM(
                    collection=collection,
                    id=record.id,
                    vector=json.dumps(list(record.vector)),
                    vector_metadata=json.dumps(
                        record.metadata or {}, ensure_ascii=False
                    ),
                )
                for record in records
            ]
        )
        self._session.commit()
        return len(records)

    def search(
        self,
        collection: str,
        query_vector: tuple[float, ...],
        top_k: int = 5,
    ) -> list[VectorHit]:
        rows = self._session.execute(
            select(
                NovelVectorORM.id,
                NovelVectorORM.vector,
                NovelVectorORM.vector_metadata,
            ).where(NovelVectorORM.collection == collection)
        ).all()
        hits: list[VectorHit] = []
        for row_id, vector_json, metadata_json in rows:
            vector = tuple(json.loads(vector_json))
            metadata = json.loads(metadata_json) if metadata_json else {}
            hits.append(
                VectorHit(
                    id=row_id,
                    score=_cosine(query_vector, vector),
                    metadata=metadata,
                )
            )
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[: max(top_k, 0)]

    def delete_collection(self, collection: str) -> int:
        result = self._session.execute(
            delete(NovelVectorORM).where(NovelVectorORM.collection == collection)
        )
        self._session.commit()
        return result.rowcount or 0


__all__ = [
    "SQLAlchemyNovelRepository",
    "SQLAlchemyNovelAnalysisRepository",
    "SQLAlchemyVectorIndex",
]
