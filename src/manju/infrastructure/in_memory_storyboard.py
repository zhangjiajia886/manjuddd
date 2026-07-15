"""Storyboard 的内存仓储。

为 API 组合根（Container）与测试提供无数据库依赖的分镜表存取，并支持按 shot_id
跨分镜定位 Shot，供单镜重跑端点使用。
"""
from manju.domain.storyboard import Shot, Storyboard


class InMemoryStoryboardRepository:
    """分镜表仓储：按 id 存取，支持按 shot_id 定位所属分镜与镜头。"""

    def __init__(self) -> None:
        self._items: dict[str, Storyboard] = {}

    def add(self, storyboard: Storyboard) -> None:
        self._items[storyboard.id] = storyboard

    def get(self, storyboard_id: str) -> Storyboard | None:
        return self._items.get(storyboard_id)

    def list_all(self) -> list[Storyboard]:
        return list(self._items.values())

    def find_by_shot(self, shot_id: str) -> tuple[Storyboard, Shot] | None:
        """按 shot_id 跨分镜定位 (Storyboard, Shot)；未找到返回 None。"""
        for storyboard in self._items.values():
            for shot in storyboard.shots:
                if shot.id == shot_id:
                    return storyboard, shot
        return None
