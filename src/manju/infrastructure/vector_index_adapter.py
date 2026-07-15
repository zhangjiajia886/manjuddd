"""向量索引适配器：内存实现 + Milvus 适配器骨架。

- InMemoryVectorIndex：纯 Python 余弦相似度检索，供本地开发与测试使用。
- MilvusVectorIndex：基于 pymilvus 的适配器骨架；pymilvus 未安装时构造即报错，
  不影响其余功能。真实集群联调需在装好依赖与可达地址后进行。

约束：token / 地址由构造参数（来自 Settings）传入，不硬编码。
"""
import math

from manju.application.vector_index import VectorHit, VectorRecord


def _cosine(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    """余弦相似度，零向量返回 0。"""
    if len(a) != len(b):
        raise ValueError("vector dimension mismatch")
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


class InMemoryVectorIndex:
    """内存向量索引：按集合保存向量，余弦相似度排序检索。"""

    def __init__(self) -> None:
        self._store: dict[str, dict[str, VectorRecord]] = {}

    def upsert(self, collection: str, records: list[VectorRecord]) -> int:
        bucket = self._store.setdefault(collection, {})
        for record in records:
            bucket[record.id] = record
        return len(records)

    def search(
        self,
        collection: str,
        query_vector: tuple[float, ...],
        top_k: int = 5,
    ) -> list[VectorHit]:
        bucket = self._store.get(collection, {})
        hits = [
            VectorHit(id=r.id, score=_cosine(query_vector, r.vector), metadata=r.metadata)
            for r in bucket.values()
        ]
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[: max(top_k, 0)]

    def delete_collection(self, collection: str) -> int:
        bucket = self._store.pop(collection, {})
        return len(bucket)


class MilvusVectorIndex:
    """Milvus 向量索引适配器骨架。

    依赖 pymilvus，未安装时构造即抛错，提示安装依赖；真实检索逻辑待集群联调补全。
    """

    def __init__(self, address: str, token: str = "", collection_prefix: str = "") -> None:
        if not address:
            raise ValueError("MilvusVectorIndex requires an address")
        try:
            import pymilvus  # noqa: F401
        except ImportError as exc:  # pragma: no cover - 依赖未安装时的保护
            raise RuntimeError(
                "pymilvus is required for MilvusVectorIndex; install it to enable Milvus"
            ) from exc
        self._address = address
        self._token = token
        self._collection_prefix = collection_prefix

    def upsert(self, collection: str, records: list[VectorRecord]) -> int:  # pragma: no cover
        raise NotImplementedError("Milvus upsert pending real-cluster integration")

    def search(  # pragma: no cover
        self,
        collection: str,
        query_vector: tuple[float, ...],
        top_k: int = 5,
    ) -> list[VectorHit]:
        raise NotImplementedError("Milvus search pending real-cluster integration")

    def delete_collection(self, collection: str) -> int:  # pragma: no cover
        raise NotImplementedError("Milvus delete_collection pending real-cluster integration")
