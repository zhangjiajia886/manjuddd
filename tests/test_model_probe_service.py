"""ModelProbeService 应用服务测试（§17.4）。"""
from manju.application.model_governance.gateways import GatewayRequest, GatewayResponse
from manju.application.model_governance.probe_service import ModelProbeService
from manju.domain.model_governance.values import Modality


class _StubGateway:
    def __init__(self, response=None, error: Exception | None = None) -> None:
        self._response = response
        self._error = error

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        if self._error is not None:
            raise self._error
        return self._response


class _StubResolver:
    def __init__(self, gateway=None) -> None:
        self._gateway = gateway

    def resolve(self, provider_id, model_id, modality):
        return self._gateway


def test_probe_success_saves_response_snapshot() -> None:
    gateway = _StubGateway(GatewayResponse(output={"text": "ok"}, latency_ms=10.0))
    service = ModelProbeService(_StubResolver(gateway))

    probe = service.probe(
        provider_id="bailian", model_id="qwen-max", modality=Modality.TEXT,
        request_payload={"prompt": "hi"}, timeout=30.0,
    )
    assert probe.succeeded is True
    assert probe.response_snapshot == {"text": "ok"}
    assert probe.request_snapshot == {"payload": {"prompt": "hi"}, "timeout": 30.0}
    assert probe.latency_ms >= 0.0


def test_probe_classifies_authentication_error() -> None:
    gateway = _StubGateway(error=RuntimeError("bailian http 401"))
    service = ModelProbeService(_StubResolver(gateway))

    probe = service.probe(provider_id="bailian", model_id="qwen-max", modality=Modality.TEXT)
    assert probe.succeeded is False
    assert probe.authentication_error == "bailian http 401"
    assert probe.schema_parse_error is None


def test_probe_classifies_schema_error_on_non_dict() -> None:
    gateway = _StubGateway(GatewayResponse(output={}, latency_ms=5.0))
    service = ModelProbeService(_StubResolver(gateway))

    probe = service.probe(provider_id="bailian", model_id="qwen-max", modality=Modality.TEXT)
    assert probe.succeeded is False
    assert probe.schema_parse_error == "response output is empty"


def test_probe_generic_error() -> None:
    gateway = _StubGateway(error=RuntimeError("connection reset"))
    service = ModelProbeService(_StubResolver(gateway))

    probe = service.probe(provider_id="bailian", model_id="qwen-max", modality=Modality.TEXT)
    assert probe.succeeded is False
    assert probe.error == "connection reset"
    assert probe.authentication_error is None


def test_probe_unroutable_model() -> None:
    service = ModelProbeService(_StubResolver(None))
    probe = service.probe(provider_id="ghost", model_id="x", modality=Modality.TEXT)
    assert probe.succeeded is False
    assert "no gateway" in probe.error
