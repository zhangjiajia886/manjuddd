"""ModelProbeService——单模型单接口调试应用服务（§17.4）。

对指定 provider + model + modality 发起一次探测调用，固化请求/响应快照，并把错误
归类为鉴权失败 / 响应结构解析失败 / 一般失败，产出 ModelProbeResult。探测与批量评测
共享 Gateway Port，但不经 ModelInvocationService（探测属于调试，不计入生产调用记录）。

网关由 ProbeGatewayResolver 按 (provider_id, model_id, modality) 解析；解析不到视为
不可路由失败。鉴权错误依据网关抛出的错误信息（脱敏，含 http 状态）启发式识别。
"""
import time
from typing import Protocol

from manju.application.model_governance.gateways import (
    GatewayRequest,
    GatewayResponse,
    ModelGateway,
)
from manju.domain.model_governance.trial import ModelProbeResult
from manju.domain.model_governance.values import Modality

_AUTH_MARKERS = ("http 401", "http 403", "unauthorized", "forbidden", "invalid api", "invalid key")


class ProbeGatewayResolver(Protocol):
    """探测网关解析 Port：按供应商/模型/模态解析具体网关。

    返回 None 表示不可路由（未配置该供应商或模态网关）。
    """

    def resolve(
        self, provider_id: str, model_id: str, modality: Modality
    ) -> ModelGateway | None:
        ...


class ModelProbeService:
    """单接口探测服务：发起一次调试调用并产出 ModelProbeResult。"""

    def __init__(self, resolver: ProbeGatewayResolver) -> None:
        self._resolver = resolver

    def probe(
        self,
        provider_id: str,
        model_id: str,
        modality: Modality,
        request_payload: dict[str, object] | None = None,
        timeout: float | None = None,
    ) -> ModelProbeResult:
        """对单模型单接口发起探测，固化快照并归类错误。

        timeout 仅作为请求快照的一部分记录（实际超时由网关实现持有）；解析不到网关时
        记为一般失败。鉴权类错误写入 authentication_error，响应结构异常写入
        schema_parse_error，其余写入 error。
        """
        payload = dict(request_payload or {})
        snapshot: dict[str, object] = {"payload": payload}
        if timeout is not None:
            snapshot["timeout"] = timeout
        probe = ModelProbeResult.create(
            provider_id=provider_id, model_id=model_id, modality=modality,
            request_snapshot=snapshot,
        )

        gateway = self._resolver.resolve(provider_id, model_id, modality)
        if gateway is None:
            probe.fail(f"no gateway for provider {provider_id} model {model_id}")
            return probe

        request = GatewayRequest(
            call_point_id="__probe__", provider_id=provider_id, model_id=model_id,
            payload=payload,
        )
        started = time.perf_counter()
        try:
            response = gateway.invoke(request)
        except Exception as exc:  # noqa: BLE001 - 探测需捕获任意供应商错误并归类
            latency_ms = (time.perf_counter() - started) * 1000.0
            message = str(exc)
            if self._is_auth_error(message):
                probe.fail_authentication(message, latency_ms=latency_ms)
            else:
                probe.fail(message, latency_ms=latency_ms)
            return probe

        latency_ms = (time.perf_counter() - started) * 1000.0
        schema_error = self._validate_response(response)
        if schema_error is not None:
            probe.fail_schema(schema_error, latency_ms=latency_ms)
            return probe

        probe.succeed(dict(response.output), latency_ms=latency_ms)
        return probe

    @staticmethod
    def _is_auth_error(message: str) -> bool:
        lowered = message.lower()
        return any(marker in lowered for marker in _AUTH_MARKERS)

    @staticmethod
    def _validate_response(response: GatewayResponse) -> str | None:
        """校验网关响应结构；输出非字典或为空视为结构解析失败。"""
        if not isinstance(response.output, dict):
            return f"response output is not a dict: {type(response.output).__name__}"
        if not response.output:
            return "response output is empty"
        return None
