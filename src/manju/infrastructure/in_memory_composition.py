"""合成域内存态 store：与 SQLAlchemy 版仓储接口对齐的 dict 子类。

终审 FinalReview 与发布包 PublishPackage 需要「按成片列举 / 全量列举」能力，
纯 dict 无法提供。这里用 dict 子类补齐列举方法，保持内存态与持久化态接口一致：
调用方仍可 ``store[id] = obj`` / ``store.get(id)``，额外获得 ``list_*`` 查询。
"""
from __future__ import annotations

from manju.domain.composition import FinalReview, FinalVideo, PublishPackage


class InMemoryFinalVideoStore(dict):
    """FinalVideo 内存 store：补充按剧集与全量列举。"""

    def list_all(self) -> list[FinalVideo]:
        return list(self.values())

    def list_by_episode(self, episode_id: str) -> list[FinalVideo]:
        return [fv for fv in self.values() if fv.episode_id == episode_id]


class InMemoryFinalReviewStore(dict):
    """FinalReview 内存 store：补充按成片列举。"""

    def list_by_final_video(self, final_video_id: str) -> list[FinalReview]:
        return [r for r in self.values() if r.final_video_id == final_video_id]


class InMemoryPublishPackageStore(dict):
    """PublishPackage 内存 store：补充全量列举。"""

    def list_all(self) -> list[PublishPackage]:
        return list(self.values())


__all__ = [
    "InMemoryFinalVideoStore",
    "InMemoryFinalReviewStore",
    "InMemoryPublishPackageStore",
]
