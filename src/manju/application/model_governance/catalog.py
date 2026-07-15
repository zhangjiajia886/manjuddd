"""ModelCatalog 查询服务与 ModelRegistry 同步服务。

目录是凌驾于（可能几百个）供应商模型之上的读模型，绝不作为一个大聚合一次性加载：
查询支持分页与筛选。注册服务从供应商（如百炼/火山/哈吉米）同步轻量级目录条目，
而不构建庞大的 ModelProvider 聚合。
"""
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Protocol

from manju.domain.model_governance.values import Modality


@dataclass(frozen=True)
class ModelCatalogEntry:
    """模型目录条目：轻量级读模型，不含生产绑定规则。"""

    model_id: str
    provider_id: str
    modality: Modality
    display_name: str
    capability_flags: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class CatalogPage:
    """目录分页结果。"""

    items: tuple[ModelCatalogEntry, ...]
    page: int
    page_size: int
    total: int

    @property
    def total_pages(self) -> int:
        """总页数。"""
        if self.page_size <= 0:
            return 0
        return (self.total + self.page_size - 1) // self.page_size


class ModelCatalogStore(Protocol):
    """目录存储 Port：供上插与全量读取。"""

    def upsert(self, entry: ModelCatalogEntry) -> None:
        ...

    def all(self) -> list[ModelCatalogEntry]:
        ...


class InMemoryModelCatalogStore:
    """基于内存的目录存储，供测试与本地开发使用。"""

    def __init__(self) -> None:
        self._entries: dict[tuple[str, str], ModelCatalogEntry] = {}

    def upsert(self, entry: ModelCatalogEntry) -> None:
        """按（供应商, 模型）主键上插条目。"""
        self._entries[(entry.provider_id, entry.model_id)] = entry

    def all(self) -> list[ModelCatalogEntry]:
        """返回全部目录条目。"""
        return list(self._entries.values())


class ModelCatalog:
    """基于目录存储的只读查询服务。"""

    def __init__(self, store: ModelCatalogStore) -> None:
        self._store = store

    def query(
        self,
        provider_id: str | None = None,
        modality: Modality | None = None,
        capability_flags: set[str] | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> CatalogPage:
        """按供应商/模态/能力标记筛选并分页返回目录条目。"""
        if page < 1:
            raise ValueError("page must be >= 1")
        if page_size < 1:
            raise ValueError("page_size must be >= 1")

        required_flags = frozenset(capability_flags or set())
        matched = [
            entry
            for entry in self._store.all()
            if (provider_id is None or entry.provider_id == provider_id)
            and (modality is None or entry.modality == modality)
            and required_flags.issubset(entry.capability_flags)
        ]
        matched.sort(key=lambda e: (e.provider_id, e.model_id))

        total = len(matched)
        start = (page - 1) * page_size
        items = tuple(matched[start : start + page_size])
        return CatalogPage(items=items, page=page, page_size=page_size, total=total)


class ProviderModelSource(Protocol):
    """供应商专用的模型源，产出轻量级目录条目。"""

    provider_id: str

    def fetch(self) -> Iterable[ModelCatalogEntry]:
        ...


class ModelRegistry:
    """同步服务：从供应商源填充目录存储。

    刻意逐条处理，绝不物化为一个庞大的 ModelProvider 聚合。
    """

    def __init__(self, store: ModelCatalogStore) -> None:
        self._store = store

    def sync(self, source: ProviderModelSource) -> int:
        """同步单个供应商源的条目，校验条目归属后上插，返回同步数量。"""
        count = 0
        for entry in source.fetch():
            if entry.provider_id != source.provider_id:
                raise ValueError(
                    f"source {source.provider_id} yielded entry for {entry.provider_id}"
                )
            self._store.upsert(entry)
            count += 1
        return count

    def sync_all(self, sources: Iterable[ProviderModelSource]) -> int:
        """同步多个供应商源，返回总同步数量。"""
        return sum(self.sync(source) for source in sources)
