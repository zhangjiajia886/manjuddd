"""向量索引 Port（用于 RAG 知识库检索）。

定义 application/domain 依赖的抽象接口；具体实现（Milvus / 内存）位于 infrastructure。
保持最小集合：upsert 向量、按向量检索 top-k。
"""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class VectorRecord:
    """向量记录：id、向量与可选元数据。"""

    id: str
    vector: tuple[float, ...]
    metadata: dict[str, object] | None = None


@dataclass(frozen=True)
class VectorHit:
    """检索命中：id、相似度分值与元数据。"""

    id: str
    score: float
    metadata: dict[str, object] | None = None


class VectorIndex(Protocol):
    """向量索引 Port。"""

    def upsert(self, collection: str, records: list[VectorRecord]) -> int:
        """写入/更新向量，返回写入数量。"""
        ...

    def search(
        self,
        collection: str,
        query_vector: tuple[float, ...],
        top_k: int = 5,
    ) -> list[VectorHit]:
        """按查询向量检索 top-k 命中。"""
        ...

    def delete_collection(self, collection: str) -> int:
        """删除整个集合的向量，返回删除数量（小说删除时清理其知识库）。"""
        ...
