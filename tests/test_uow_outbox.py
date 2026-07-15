from manju.domain.events import DomainEvent, DomainEventStatus, OutboxEvent
from manju.domain.project import PlatformProfile, Project
from manju.infrastructure.database import Base, build_engine, build_session_factory
from manju.infrastructure.in_memory import InMemoryUnitOfWork
from manju.infrastructure.sqlalchemy_uow import SQLAlchemyUnitOfWork
from manju.workers.outbox_publisher import OutboxPublisher


def build_project() -> Project:
    return Project.create(
        title="测试漫剧",
        genre="玄幻",
        synopsis="少年觉醒隐藏血脉。",
        target_platform=PlatformProfile(
            platform="douyin",
            target_duration_sec=60,
            aspect_ratio="9:16",
        ),
        total_episodes=12,
    )


def test_aggregate_save_and_outbox_write_commit_together() -> None:
    uow = InMemoryUnitOfWork()
    project = build_project()
    event = DomainEvent.create(
        event_type="ProjectCreated",
        aggregate_type="Project",
        aggregate_id=project.id,
        payload={"title": project.title},
    )

    uow.projects.add(project)
    uow.collect_event(event)
    uow.commit()

    assert uow.projects.get(project.id) is project
    assert len(uow.outbox.list_pending()) == 1
    assert uow.outbox.list_pending()[0].event == event


def test_rollback_discards_pending_events() -> None:
    uow = InMemoryUnitOfWork()
    project = build_project()
    event = DomainEvent.create(
        event_type="ProjectCreated",
        aggregate_type="Project",
        aggregate_id=project.id,
    )

    uow.projects.add(project)
    uow.collect_event(event)
    uow.rollback()

    assert uow.outbox.list_pending() == []
    assert uow.rolled_back is True


def test_pending_event_can_be_published() -> None:
    uow = InMemoryUnitOfWork()
    event = DomainEvent.create(
        event_type="ProjectCreated",
        aggregate_type="Project",
        aggregate_id="project-1",
    )
    published_ids: list[str] = []

    uow.collect_event(event)
    uow.commit()
    publisher = OutboxPublisher(
        outbox=uow.outbox,
        publish=lambda outbox_event: published_ids.append(outbox_event.event.id),
    )

    published_count = publisher.publish_pending()

    assert published_count == 1
    assert published_ids == [event.id]
    assert uow.outbox.list_all()[0].status == DomainEventStatus.PUBLISHED


def test_failed_event_stays_pending_for_retry_until_limit() -> None:
    """失败事件在未达重试上限前保持 pending，可被下一轮重新投递。"""
    uow = InMemoryUnitOfWork()
    event = DomainEvent.create(
        event_type="ProjectCreated", aggregate_type="Project", aggregate_id="project-1",
    )
    uow.collect_event(event)
    uow.commit()

    def always_fail(_outbox_event: OutboxEvent) -> None:
        raise RuntimeError("broker down")

    publisher = OutboxPublisher(outbox=uow.outbox, publish=always_fail, max_retries=3)

    # 第 1 次失败：retry_count=1，仍 pending
    assert publisher.publish_pending() == 0
    stored = uow.outbox.list_all()[0]
    assert stored.retry_count == 1
    assert stored.status == DomainEventStatus.PENDING
    assert uow.outbox.list_pending() == [stored]

    # 第 2 次失败：retry_count=2，仍 pending
    assert publisher.publish_pending() == 0
    assert stored.retry_count == 2
    assert stored.status == DomainEventStatus.PENDING

    # 第 3 次失败：达上限 retry_count=3，转 failed 死信，不再 pending
    assert publisher.publish_pending() == 0
    assert stored.retry_count == 3
    assert stored.status == DomainEventStatus.FAILED
    assert uow.outbox.list_pending() == []


def test_failed_event_recovers_and_publishes_on_retry() -> None:
    """先失败后恢复:重投成功则转 published，错误信息清空。"""
    uow = InMemoryUnitOfWork()
    event = DomainEvent.create(
        event_type="ProjectCreated", aggregate_type="Project", aggregate_id="project-1",
    )
    uow.collect_event(event)
    uow.commit()

    attempts: list[str] = []

    def fail_once(outbox_event: OutboxEvent) -> None:
        attempts.append(outbox_event.event.id)
        if len(attempts) == 1:
            raise RuntimeError("transient error")

    publisher = OutboxPublisher(outbox=uow.outbox, publish=fail_once, max_retries=3)

    assert publisher.publish_pending() == 0
    stored = uow.outbox.list_all()[0]
    assert stored.retry_count == 1
    assert stored.status == DomainEventStatus.PENDING

    # 第二轮恢复
    assert publisher.publish_pending() == 1
    assert stored.status == DomainEventStatus.PUBLISHED
    assert stored.error_message is None


def build_sql_uow() -> SQLAlchemyUnitOfWork:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    return SQLAlchemyUnitOfWork(build_session_factory(engine))


def test_sql_path_retry_count_persists_across_rounds() -> None:
    """SQL 路径回归:retry_count 必须跨轮持久化。

    SQL 仓储每轮从行重建 OutboxEvent 对象，若 publisher 不回写 outbox.add，
    重试计数将永远停在 1、事件无法转入死信。此测试锁死该修复。
    """
    uow = build_sql_uow()
    event = DomainEvent.create(
        event_type="ProjectCreated", aggregate_type="Project", aggregate_id="project-1",
    )
    with uow:
        uow.collect_event(event)
        uow.commit()

    def always_fail(_outbox_event: OutboxEvent) -> None:
        raise RuntimeError("broker down")

    with uow:
        publisher = OutboxPublisher(outbox=uow.outbox, publish=always_fail, max_retries=3)
        publisher.publish_pending()  # round 1 -> retry_count=1
        uow.commit()
    with uow:
        publisher = OutboxPublisher(outbox=uow.outbox, publish=always_fail, max_retries=3)
        publisher.publish_pending()  # round 2 -> retry_count=2
        uow.commit()
    with uow:
        publisher = OutboxPublisher(outbox=uow.outbox, publish=always_fail, max_retries=3)
        publisher.publish_pending()  # round 3 -> retry_count=3, failed
        uow.commit()

    with uow:
        pending = uow.outbox.list_pending()
        assert pending == []  # 已转死信，不再 pending
