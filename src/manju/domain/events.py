from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class DomainEventStatus(StrEnum):
    PENDING = "pending"
    PUBLISHED = "published"
    FAILED = "failed"


@dataclass(frozen=True)
class DomainEvent:
    id: str
    event_type: str
    aggregate_type: str
    aggregate_id: str
    payload: dict[str, object]
    occurred_at: datetime

    @classmethod
    def create(
        cls,
        event_type: str,
        aggregate_type: str,
        aggregate_id: str,
        payload: dict[str, object] | None = None,
    ) -> "DomainEvent":
        return cls(
            id=str(uuid4()),
            event_type=event_type,
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            payload=payload or {},
            occurred_at=datetime.now(UTC),
        )


@dataclass
class OutboxEvent:
    id: str
    event: DomainEvent
    status: DomainEventStatus = DomainEventStatus.PENDING
    error_message: str | None = None
    retry_count: int = 0

    @classmethod
    def from_domain_event(cls, event: DomainEvent) -> "OutboxEvent":
        return cls(id=str(uuid4()), event=event)

    def mark_published(self) -> None:
        self.status = DomainEventStatus.PUBLISHED
        self.error_message = None

    def mark_failed(self, error_message: str, max_retries: int = 3) -> None:
        """记录一次发布失败：累计重试次数。

        未达重试上限时保持 pending，使事件在下一轮轮询中被重新投递；
        达到上限则转入 failed 死信状态，停止重投，需人工介入排查。
        """
        self.retry_count += 1
        self.error_message = error_message
        if self.retry_count >= max_retries:
            self.status = DomainEventStatus.FAILED
        else:
            self.status = DomainEventStatus.PENDING


@dataclass
class EventCollector:
    events: list[DomainEvent] = field(default_factory=list)

    def record(self, event: DomainEvent) -> None:
        self.events.append(event)

    def drain(self) -> list[DomainEvent]:
        events = list(self.events)
        self.events.clear()
        return events


def collect_events(collectors: Iterable[EventCollector]) -> list[DomainEvent]:
    events: list[DomainEvent] = []
    for collector in collectors:
        events.extend(collector.drain())
    return events
