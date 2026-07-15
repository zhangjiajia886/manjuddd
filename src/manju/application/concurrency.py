"""并发与幂等的应用层原语（Concurrency Primitives）。

对应 §15 P1。为队列驱动的工作流提供三类原语，全部以 Port + 内存实现给出，
真实实现（Redis / DB 唯一约束 / 分布式锁）在 infrastructure 按 Port 注入：

- IdempotencyStore：记录某 IdempotencyKey 的首个结果，重复请求直接返回首结果，
  保证"重复启动 / 重复执行 / 重复调用 / 重复保存"只产生一份有效结果。
- ResourceLock：按资源维度（workflow_run_id / shot_id）串行化写入，避免并发写冲突。
- LateReturnGuard：识别后台任务的晚返回——当任务携带的 token 已过期（资源已被
  更新或锁定），拒绝其写回，避免旧任务覆盖新选择。
"""
from contextlib import contextmanager
from typing import Protocol

from manju.domain.idempotency import IdempotencyKey


class IdempotencyStore(Protocol):
    """幂等存储 Port：按幂等键去重并复用首个结果。"""

    def get(self, key: IdempotencyKey) -> object | None:
        ...

    def put_if_absent(self, key: IdempotencyKey, result: object) -> object:
        ...


class InMemoryIdempotencyStore(IdempotencyStore):
    """内存幂等存储：首次写入结果，后续重复键返回已存结果。"""

    def __init__(self) -> None:
        self._results: dict[str, object] = {}

    def get(self, key: IdempotencyKey) -> object | None:
        return self._results.get(str(key))

    def put_if_absent(self, key: IdempotencyKey, result: object) -> object:
        """若键不存在则写入并返回新结果；否则返回首个已存结果（去重）。"""
        existing = self._results.get(str(key))
        if existing is not None:
            return existing
        self._results[str(key)] = result
        return result

    @property
    def size(self) -> int:
        return len(self._results)


class ResourceBusyError(RuntimeError):
    """资源已被占用：在非阻塞模式下尝试获取已持有的锁。"""


class ResourceLock:
    """资源维度锁：按 key（如 workflow_run_id / shot_id）串行化临界区写入。

    单进程内存实现，用于表达"同一资源同一时刻只允许一个写入者"的不变量。
    """

    def __init__(self) -> None:
        self._held: set[str] = set()

    @contextmanager
    def acquire(self, key: str):
        """获取资源锁；若已被持有则抛 ResourceBusyError，离开上下文自动释放。"""
        if key in self._held:
            raise ResourceBusyError(f"resource {key} is busy")
        self._held.add(key)
        try:
            yield
        finally:
            self._held.discard(key)

    def is_locked(self, key: str) -> bool:
        return key in self._held


class StaleTaskError(RuntimeError):
    """晚返回：后台任务携带的 token 已过期，其写回被拒绝。"""


class LateReturnGuard:
    """晚返回守卫：用单调递增 token 判定后台任务结果是否仍然有效。

    资源每次有新的有效进展（如重新选择 / 重新生成）就 advance 一次 token；
    后台任务在投递时记录当时的 token，回写前用 ensure_fresh 校验：
    若资源 token 已前进，说明已有更新的选择，旧任务结果被判为过期并拒绝写回。
    """

    def __init__(self) -> None:
        self._tokens: dict[str, int] = {}

    def issue(self, resource_key: str) -> int:
        """为资源签发当前 token（不存在则从 0 开始）。"""
        return self._tokens.setdefault(resource_key, 0)

    def advance(self, resource_key: str) -> int:
        """资源产生新的有效进展，token 前进一位，使更早的在途任务过期。"""
        current = self._tokens.get(resource_key, 0) + 1
        self._tokens[resource_key] = current
        return current

    def is_fresh(self, resource_key: str, task_token: int) -> bool:
        return task_token == self._tokens.get(resource_key, 0)

    def ensure_fresh(self, resource_key: str, task_token: int) -> None:
        """校验在途任务是否仍为最新；过期则抛 StaleTaskError 拒绝写回。"""
        if not self.is_fresh(resource_key, task_token):
            raise StaleTaskError(
                f"task token {task_token} for {resource_key} is stale; "
                f"current is {self._tokens.get(resource_key, 0)}"
            )
