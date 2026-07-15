"""ModelInvocationService 接入 ContractValidator 的结构化输出校验测试。"""
from manju.application.contract_validator import ContractValidator
from manju.application.model_governance.gateways import GatewayResponse
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.invocation import InvocationStatus
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.values import Modality, OutputType


class StubGateway:
    """返回预设输出的桩网关。"""

    def __init__(self, output: dict[str, object]) -> None:
        self._output = output

    def invoke(self, request) -> GatewayResponse:  # noqa: ANN001
        return GatewayResponse(output=self._output, latency_ms=10.0, cost=0.001)


def build_binding(requires_structured_output: bool) -> tuple[ModelCallPoint, ModelBinding]:
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    capability = ModelCapability.create(
        model_id="qwen", provider_id="bailian", modality=Modality.TEXT,
        output_types={OutputType.TEXT, OutputType.JSON},
        supports_structured_output=True,
    )
    call_point = ModelCallPoint.create(
        call_point_id="storyboard.shot.build", name="分镜",
        modality=Modality.TEXT, requires_structured_output=requires_structured_output,
    )
    binding = ModelBinding.create(call_point, provider, capability, is_default=True)
    return call_point, binding


def _validator() -> ContractValidator:
    return ContractValidator(
        output_schema={
            "type": "object",
            "required": ["shots"],
            "properties": {"shots": {"type": "array"}},
        }
    )


def test_structured_output_invalid_marks_invocation_failed() -> None:
    call_point, binding = build_binding(requires_structured_output=True)
    service = ModelInvocationService()

    invocation = service.call(
        gateway=StubGateway({"wrong": "x"}),
        call_point=call_point,
        binding=binding,
        payload={"task": "storyboard"},
        output_validator=_validator(),
    )

    assert invocation.status == InvocationStatus.FAILED
    assert "output contract validation failed" in invocation.error_message


def test_structured_output_valid_marks_invocation_succeeded() -> None:
    call_point, binding = build_binding(requires_structured_output=True)
    service = ModelInvocationService()

    invocation = service.call(
        gateway=StubGateway({"shots": [{"index": 1}]}),
        call_point=call_point,
        binding=binding,
        payload={"task": "storyboard"},
        output_validator=_validator(),
    )

    assert invocation.status == InvocationStatus.SUCCEEDED


def test_non_structured_call_point_skips_validation() -> None:
    call_point, binding = build_binding(requires_structured_output=False)
    service = ModelInvocationService()

    invocation = service.call(
        gateway=StubGateway({"wrong": "x"}),
        call_point=call_point,
        binding=binding,
        payload={"task": "intent"},
        output_validator=_validator(),
    )

    assert invocation.status == InvocationStatus.SUCCEEDED
