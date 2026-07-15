"""模型治理上下文的 Gateway Port。

Domain/application 代码只依赖这些 Protocol；具体适配器（infrastructure）用 SDK/HTTP 实现。
所有调用统一经过 ModelInvocationService，每次调用（含 Fake）都会记录 ModelInvocation。
"""
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class GatewayRequest:
    """Gateway 请求：包含调用点、供应商、模型与载荷。"""

    call_point_id: str
    provider_id: str
    model_id: str
    payload: dict[str, object]
    stage_run_id: str | None = None
    step_run_id: str | None = None


@dataclass(frozen=True)
class GatewayResponse:
    """Gateway 响应：包含输出、耗时与成本。"""

    output: dict[str, object]
    latency_ms: float
    cost: float = 0.0


class ModelGateway(Protocol):
    """模型网关基础 Port。"""

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        ...


class LLMGateway(ModelGateway, Protocol):
    """文本大模型网关 Port。"""

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        ...


class StreamingLLMGateway(LLMGateway, Protocol):
    """支持流式生成的文本大模型网关 Port：逐块产出增量文本。"""

    def stream(self, request: GatewayRequest) -> Iterator[str]:
        ...


class ImageModelGateway(ModelGateway, Protocol):
    """图像模型网关 Port。"""

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        ...


class VideoModelGateway(ModelGateway, Protocol):
    """视频模型网关 Port。"""

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        ...


class AudioModelGateway(ModelGateway, Protocol):
    """音频模型网关 Port。"""

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        ...


class EmbeddingGateway(ModelGateway, Protocol):
    """向量嵌入网关 Port。"""

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        ...
