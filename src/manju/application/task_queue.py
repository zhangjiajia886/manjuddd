"""任务队列配置（Task Queue Configuration）。

对应 §15 P1。队列驱动的工作流把不同性质的工作投递到不同队列：编排、文本生成、
图像生成、人工审核。各队列的并发度、优先级与重试策略差异很大——出图算力贵需限并发，
人工审核不应自动重试。本模块把这些队列契约表达为领域配置值对象与注册表。

设计要点：
- QueueConfig 是不可变值对象，声明队列的名称与调度策略，不绑定任何中间件实现。
- QueueRegistry 持有标准队列集合，应用/基础设施按名取用；真实投递（Redis / Celery /
  SQS 等）由 infrastructure 按这些契约适配。
- 纯领域配置，不依赖框架。
"""
from dataclasses import dataclass
from enum import StrEnum


class QueuePriority(StrEnum):
    """队列优先级：调度器据此决定争抢资源时的先后。"""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"


@dataclass(frozen=True)
class QueueConfig:
    """队列配置值对象：声明一个任务队列的调度契约。

    - name：队列名（全局唯一标识）。
    - concurrency：最大并发处理数（>=1）。
    - priority：调度优先级。
    - max_retries：失败自动重试次数（0 表示不自动重试，如人工审核队列）。
    - retry_backoff_sec：重试退避基准秒数（指数退避的基数，>=0）。
    - visibility_timeout_sec：消息可见性超时秒数，超时未确认则重新可投递（>=1）。
    """

    name: str
    concurrency: int = 1
    priority: QueuePriority = QueuePriority.NORMAL
    max_retries: int = 3
    retry_backoff_sec: float = 5.0
    visibility_timeout_sec: int = 60

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("QueueConfig.name is required")
        if self.concurrency < 1:
            raise ValueError("QueueConfig.concurrency must be >= 1")
        if self.max_retries < 0:
            raise ValueError("QueueConfig.max_retries must be >= 0")
        if self.retry_backoff_sec < 0:
            raise ValueError("QueueConfig.retry_backoff_sec must be >= 0")
        if self.visibility_timeout_sec < 1:
            raise ValueError("QueueConfig.visibility_timeout_sec must be >= 1")

    @property
    def auto_retry(self) -> bool:
        """是否启用自动重试。"""
        return self.max_retries > 0

    def backoff_for_attempt(self, attempt: int) -> float:
        """第 attempt 次重试（从 1 起）的指数退避秒数：base * 2**(attempt-1)。"""
        if attempt < 1:
            raise ValueError("attempt must be >= 1")
        return self.retry_backoff_sec * (2 ** (attempt - 1))


# 标准队列名常量，供调用方引用，避免散落字符串。
WORKFLOW_QUEUE = "workflow_queue"
LLM_QUEUE = "llm_queue"
IMAGE_QUEUE = "image_queue"
REVIEW_QUEUE = "review_queue"


def _default_queues() -> dict[str, QueueConfig]:
    """四个标准队列的默认配置，特性按工作性质差异化。"""
    return {
        # 编排：驱动状态机，中并发、高优先，快速重试
        WORKFLOW_QUEUE: QueueConfig(
            name=WORKFLOW_QUEUE,
            concurrency=8,
            priority=QueuePriority.HIGH,
            max_retries=3,
            retry_backoff_sec=2.0,
            visibility_timeout_sec=60,
        ),
        # 文本生成：吞吐型，高并发，可重试，中等可见性超时
        LLM_QUEUE: QueueConfig(
            name=LLM_QUEUE,
            concurrency=16,
            priority=QueuePriority.NORMAL,
            max_retries=3,
            retry_backoff_sec=5.0,
            visibility_timeout_sec=120,
        ),
        # 图像生成：算力贵，低并发，长可见性超时，重试谨慎
        IMAGE_QUEUE: QueueConfig(
            name=IMAGE_QUEUE,
            concurrency=4,
            priority=QueuePriority.NORMAL,
            max_retries=2,
            retry_backoff_sec=10.0,
            visibility_timeout_sec=600,
        ),
        # 人工审核：等待人介入，不自动重试，超长可见性超时
        REVIEW_QUEUE: QueueConfig(
            name=REVIEW_QUEUE,
            concurrency=1,
            priority=QueuePriority.LOW,
            max_retries=0,
            retry_backoff_sec=0.0,
            visibility_timeout_sec=3600,
        ),
    }


class QueueRegistry:
    """队列注册表：持有标准队列配置，按名取用并支持覆盖注册。"""

    def __init__(self, configs: dict[str, QueueConfig] | None = None) -> None:
        self._configs: dict[str, QueueConfig] = configs or _default_queues()

    def register(self, config: QueueConfig) -> None:
        """注册或覆盖一个队列配置。"""
        self._configs[config.name] = config

    def get(self, name: str) -> QueueConfig:
        """按名取队列配置；不存在则抛错。"""
        config = self._configs.get(name)
        if config is None:
            raise KeyError(f"queue not registered: {name}")
        return config

    def names(self) -> tuple[str, ...]:
        return tuple(self._configs.keys())

    @property
    def configs(self) -> tuple[QueueConfig, ...]:
        return tuple(self._configs.values())
