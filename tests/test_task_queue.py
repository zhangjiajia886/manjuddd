"""§15 任务队列配置测试：四个标准队列契约、校验与退避策略。"""
import pytest

from manju.application.task_queue import (
    IMAGE_QUEUE,
    LLM_QUEUE,
    REVIEW_QUEUE,
    WORKFLOW_QUEUE,
    QueueConfig,
    QueuePriority,
    QueueRegistry,
)


def test_registry_has_four_standard_queues() -> None:
    registry = QueueRegistry()
    assert set(registry.names()) == {
        WORKFLOW_QUEUE, LLM_QUEUE, IMAGE_QUEUE, REVIEW_QUEUE
    }


def test_workflow_queue_is_high_priority() -> None:
    config = QueueRegistry().get(WORKFLOW_QUEUE)
    assert config.priority == QueuePriority.HIGH
    assert config.concurrency == 8
    assert config.auto_retry is True


def test_llm_queue_high_concurrency() -> None:
    config = QueueRegistry().get(LLM_QUEUE)
    assert config.concurrency == 16
    assert config.auto_retry is True


def test_image_queue_low_concurrency_long_visibility() -> None:
    config = QueueRegistry().get(IMAGE_QUEUE)
    assert config.concurrency == 4
    assert config.visibility_timeout_sec == 600


def test_review_queue_no_auto_retry() -> None:
    config = QueueRegistry().get(REVIEW_QUEUE)
    assert config.max_retries == 0
    assert config.auto_retry is False
    assert config.priority == QueuePriority.LOW


def test_get_unknown_queue_raises() -> None:
    with pytest.raises(KeyError, match="queue not registered"):
        QueueRegistry().get("nope_queue")


def test_register_overrides_config() -> None:
    registry = QueueRegistry()
    custom = QueueConfig(name=IMAGE_QUEUE, concurrency=2)
    registry.register(custom)
    assert registry.get(IMAGE_QUEUE).concurrency == 2


def test_register_new_queue() -> None:
    registry = QueueRegistry()
    registry.register(QueueConfig(name="tts_queue", concurrency=3))
    assert "tts_queue" in registry.names()


def test_exponential_backoff() -> None:
    config = QueueConfig(name="q", retry_backoff_sec=5.0)
    assert config.backoff_for_attempt(1) == 5.0
    assert config.backoff_for_attempt(2) == 10.0
    assert config.backoff_for_attempt(3) == 20.0


def test_backoff_requires_positive_attempt() -> None:
    config = QueueConfig(name="q")
    with pytest.raises(ValueError, match="attempt must be >= 1"):
        config.backoff_for_attempt(0)


def test_config_validates_fields() -> None:
    with pytest.raises(ValueError, match="name is required"):
        QueueConfig(name="")
    with pytest.raises(ValueError, match="concurrency must be >= 1"):
        QueueConfig(name="q", concurrency=0)
    with pytest.raises(ValueError, match="max_retries must be >= 0"):
        QueueConfig(name="q", max_retries=-1)
    with pytest.raises(ValueError, match="retry_backoff_sec must be >= 0"):
        QueueConfig(name="q", retry_backoff_sec=-1.0)
    with pytest.raises(ValueError, match="visibility_timeout_sec must be >= 1"):
        QueueConfig(name="q", visibility_timeout_sec=0)


def test_custom_registry_from_configs() -> None:
    registry = QueueRegistry({"only": QueueConfig(name="only")})
    assert registry.names() == ("only",)
    assert len(registry.configs) == 1
