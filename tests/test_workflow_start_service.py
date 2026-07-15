from manju.application.concurrency import (
    InMemoryIdempotencyStore,
    LateReturnGuard,
)
from manju.application.workflow_run_factory import WorkflowRunFactory
from manju.application.workflow_start_service import WorkflowStartService
from manju.domain.artifact import Artifact, ArtifactType
from manju.domain.workflow import StaleVersionError, WorkflowStage, WorkflowTemplate
from manju.infrastructure.in_memory import InMemoryUnitOfWork

import pytest


def _template() -> WorkflowTemplate:
    return WorkflowTemplate.create(
        template_id="standard_short_drama", version=1, name="标准短剧", platform="douyin",
        stages=[
            WorkflowStage(
                stage_name="intent", stage_type="EPISODE_LEVEL", executor="IntentExec",
                agent_type="PlanAgent", agent_policy_id="plan_v1",
            ),
        ],
    )


def _service() -> tuple[WorkflowStartService, InMemoryUnitOfWork]:
    uow = InMemoryUnitOfWork()
    service = WorkflowStartService(
        uow=uow,
        factory=WorkflowRunFactory(),
        idempotency_store=InMemoryIdempotencyStore(),
    )
    return service, uow


def test_repeated_start_does_not_create_duplicate_workflow_run() -> None:
    service, uow = _service()
    template = _template()

    first = service.start(template, project_id="p-1", episode_id="e-1")
    second = service.start(template, project_id="p-1", episode_id="e-1")

    assert first.id == second.id
    assert len(uow.workflow_runs.list_all()) == 1


def test_different_episode_creates_distinct_run() -> None:
    service, uow = _service()
    template = _template()

    run_a = service.start(template, project_id="p-1", episode_id="e-1")
    run_b = service.start(template, project_id="p-1", episode_id="e-2")

    assert run_a.id != run_b.id
    assert len(uow.workflow_runs.list_all()) == 2


def test_optimistic_version_bumps_and_detects_conflict() -> None:
    service, _ = _service()
    run = service.start(_template(), project_id="p-1", episode_id="e-1")

    assert run.version == 0
    run.bump_version(expected_version=0)
    assert run.version == 1

    # 基于过期版本的并发写入被拒绝
    with pytest.raises(StaleVersionError):
        run.bump_version(expected_version=0)


def test_locked_artifact_not_overwritten_by_background_task() -> None:
    # 模拟：导演已选定并锁定某 Shot 的 Artifact，旧的后台出图任务晚返回
    guard = LateReturnGuard()
    artifact = Artifact.create(
        artifact_type=ArtifactType.IMAGE, uri="storage://shot-1.png",
        owner_type="shot", owner_id="shot-1", created_by_step_run_id="step-1",
    )
    stale_token = guard.issue("shot-1")
    artifact.lock()
    guard.advance("shot-1")  # 锁定即视为新的有效进展

    # 晚返回的后台任务尝试写回：既被晚返回守卫拒绝，也被锁定保护拦截
    with pytest.raises(Exception):
        guard.ensure_fresh("shot-1", stale_token)
    with pytest.raises(ValueError, match="Locked artifact cannot be replaced"):
        artifact.ensure_can_replace()
