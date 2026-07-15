"""用于测试与本地开发的 Fake 网关。

它们仍然经过同一个 ModelInvocationService，因此每次调用都会记录
ModelInvocation，与真实供应商调用完全一致。
"""
from collections.abc import Callable

from manju.application.model_governance.gateways import (
    GatewayRequest,
    GatewayResponse,
)


class FakeLLMGateway:
    """文本大模型的 Fake 网关。"""

    def __init__(
        self,
        responder: Callable[[GatewayRequest], dict[str, object]] | None = None,
        latency_ms: float = 12.0,
        cost: float = 0.001,
        fail: bool = False,
    ) -> None:
        self._responder = responder
        self._latency_ms = latency_ms
        self._cost = cost
        self._fail = fail

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        if self._fail:
            raise RuntimeError("fake llm failure")
        output = (
            self._responder(request)
            if self._responder
            else {"text": f"fake-llm:{request.model_id}"}
        )
        return GatewayResponse(output=output, latency_ms=self._latency_ms, cost=self._cost)


class FakeImageGateway:
    """图像模型的 Fake 网关。"""

    def __init__(
        self,
        latency_ms: float = 80.0,
        cost: float = 0.02,
        fail: bool = False,
    ) -> None:
        self._latency_ms = latency_ms
        self._cost = cost
        self._fail = fail

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        if self._fail:
            raise RuntimeError("fake image failure")
        return GatewayResponse(
            output={"image_uri": f"fake://image/{request.model_id}"},
            latency_ms=self._latency_ms,
            cost=self._cost,
        )


class FakeVideoGateway:
    """视频模型的 Fake 网关：输出 video_uri，供镜头级视频生成链路本地打通。"""

    def __init__(
        self,
        latency_ms: float = 200.0,
        cost: float = 0.05,
        fail: bool = False,
    ) -> None:
        self._latency_ms = latency_ms
        self._cost = cost
        self._fail = fail

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        if self._fail:
            raise RuntimeError("fake video failure")
        return GatewayResponse(
            output={"video_uri": f"fake://video/{request.model_id}"},
            latency_ms=self._latency_ms,
            cost=self._cost,
        )
