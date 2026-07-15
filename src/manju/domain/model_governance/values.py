"""模型治理上下文的公共枚举与值对象。"""
from dataclasses import dataclass
from enum import StrEnum


class Modality(StrEnum):
    """模态：文本、图像、视频、音频、向量。"""

    TEXT = "text"
    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    EMBEDDING = "embedding"


class CallMode(StrEnum):
    """调用模式：同步、流式、异步轮询。"""

    SYNC = "sync"
    STREAMING = "streaming"
    ASYNC_POLLING = "async_polling"


class OutputType(StrEnum):
    """输出类型。"""

    TEXT = "text"
    JSON = "json"
    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    EMBEDDING = "embedding"


class ProviderStatus(StrEnum):
    """供应商启用状态。"""

    ENABLED = "enabled"
    DISABLED = "disabled"


class HealthState(StrEnum):
    """健康状态：可用、降级、不可用。"""

    AVAILABLE = "available"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class ModelHealthStatus:
    """描述供应商/模型当前健康状况的值对象。"""

    state: HealthState = HealthState.AVAILABLE
    success_rate: float = 1.0
    avg_latency_ms: float = 0.0

    @property
    def is_available(self) -> bool:
        """是否完全可用（状态为 available）。"""
        return self.state == HealthState.AVAILABLE

    @property
    def is_usable(self) -> bool:
        """是否可用（只要不是 unavailable 即可）。"""
        return self.state != HealthState.UNAVAILABLE
