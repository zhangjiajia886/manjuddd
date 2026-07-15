from collections.abc import Callable

from manju.application.ports import OutboxRepository
from manju.domain.events import OutboxEvent


class OutboxPublisher:
    """轮询投递待发布事件；失败事件按重试上限重投，超限转死信。

    每次状态变更后调用 outbox.add 回写持久化，确保 retry_count 与 status
    在存储侧生效（SQL 路径每轮从行重建对象，不回写则重试计数会丢失）。
    """

    def __init__(
        self,
        outbox: OutboxRepository,
        publish: Callable[[OutboxEvent], None],
        max_retries: int = 3,
    ) -> None:
        self._outbox = outbox
        self._publish = publish
        self._max_retries = max_retries

    def publish_pending(self) -> int:
        published_count = 0
        for event in self._outbox.list_pending():
            try:
                self._publish(event)
            except Exception as exc:
                event.mark_failed(str(exc), max_retries=self._max_retries)
                self._outbox.add(event)
                continue
            event.mark_published()
            self._outbox.add(event)
            published_count += 1
        return published_count
