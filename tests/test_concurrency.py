import pytest

from manju.application.concurrency import (
    InMemoryIdempotencyStore,
    LateReturnGuard,
    ResourceBusyError,
    ResourceLock,
    StaleTaskError,
)
from manju.domain.idempotency import IdempotencyKey


def test_workflow_start_key_is_deterministic() -> None:
    a = IdempotencyKey.for_workflow_start("tpl", 1, "project-1", "ep-1")
    b = IdempotencyKey.for_workflow_start("tpl", 1, "project-1", "ep-1")
    assert a == b
    assert str(a).startswith("workflow_start:")


def test_workflow_start_key_differs_by_dimension() -> None:
    base = IdempotencyKey.for_workflow_start("tpl", 1, "project-1", "ep-1")
    assert base != IdempotencyKey.for_workflow_start("tpl", 2, "project-1", "ep-1")
    assert base != IdempotencyKey.for_workflow_start("tpl", 1, "project-2", "ep-1")
    assert base != IdempotencyKey.for_workflow_start("tpl", 1, "project-1", "ep-2")


def test_model_call_key_ignores_dict_order() -> None:
    a = IdempotencyKey.for_model_call("cp", {"a": 1, "b": 2})
    b = IdempotencyKey.for_model_call("cp", {"b": 2, "a": 1})
    assert a == b


def test_key_requires_scope_and_value() -> None:
    with pytest.raises(ValueError, match="scope is required"):
        IdempotencyKey(scope="", value="x")
    with pytest.raises(ValueError, match="value is required"):
        IdempotencyKey(scope="s", value="")


def test_idempotency_store_returns_first_result() -> None:
    store = InMemoryIdempotencyStore()
    key = IdempotencyKey.for_stage_execution("wf-1", "intent")

    first = store.put_if_absent(key, "run-1")
    second = store.put_if_absent(key, "run-2")

    assert first == "run-1"
    assert second == "run-1"  # 重复键返回首个结果
    assert store.get(key) == "run-1"
    assert store.size == 1


def test_resource_lock_serializes_writes() -> None:
    lock = ResourceLock()
    with lock.acquire("wf-1"):
        assert lock.is_locked("wf-1") is True
        with pytest.raises(ResourceBusyError):
            with lock.acquire("wf-1"):
                pass
    assert lock.is_locked("wf-1") is False


def test_resource_lock_allows_different_keys() -> None:
    lock = ResourceLock()
    with lock.acquire("wf-1"):
        with lock.acquire("shot-9"):
            assert lock.is_locked("shot-9") is True


def test_late_return_guard_rejects_stale_task() -> None:
    guard = LateReturnGuard()
    token = guard.issue("shot-1")  # 后台任务投递时记录 token

    # 期间资源有了新的有效进展（如导演重新选择）
    guard.advance("shot-1")

    assert guard.is_fresh("shot-1", token) is False
    with pytest.raises(StaleTaskError):
        guard.ensure_fresh("shot-1", token)


def test_late_return_guard_accepts_fresh_task() -> None:
    guard = LateReturnGuard()
    token = guard.issue("shot-1")
    guard.ensure_fresh("shot-1", token)  # 无新进展，token 仍为最新
    assert guard.is_fresh("shot-1", token) is True
