"""ModelInvocationService——模型调用的唯一入口。

所有模型调用（真实或 Fake）都必须经过该服务，以保证总是记录 ModelInvocation（包括失败）。
当调用点要求结构化输出（requires_structured_output）时，服务在记录成功前会用
ContractValidator 校验输出快照，校验失败则将该次调用标记为失败。
"""
from manju.application.contract_validator import ContractValidator
from manju.application.model_governance.gateways import GatewayRequest, ModelGateway
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.invocation import ModelInvocation


class ModelInvocationService:
    """模型调用服务：统一路由模型调用并记录每一次 ModelInvocation。"""

    def __init__(self) -> None:
        self._invocations: list[ModelInvocation] = []

    @property
    def invocations(self) -> list[ModelInvocation]:
        """返回已记录的调用副本。"""
        return list(self._invocations)

    def call(
        self,
        gateway: ModelGateway,
        call_point: ModelCallPoint,
        binding: ModelBinding,
        payload: dict[str, object],
        stage_run_id: str | None = None,
        step_run_id: str | None = None,
        output_validator: ContractValidator | None = None,
    ) -> ModelInvocation:
        """执行一次模型调用：校验绑定归属、调用网关，并记录成功/失败结果。

        当调用点 requires_structured_output 为真且提供了 output_validator 时，
        对网关返回的输出执行结构化校验；校验不通过则记录为失败调用。
        """
        if binding.call_point_id != call_point.call_point_id:
            raise ValueError("binding does not belong to this call point")

        invocation = ModelInvocation.start(
            call_point_id=call_point.call_point_id,
            provider_id=binding.provider_id,
            model_id=binding.model_id,
            input_snapshot=payload,
            stage_run_id=stage_run_id,
            step_run_id=step_run_id,
        )
        request = GatewayRequest(
            call_point_id=call_point.call_point_id,
            provider_id=binding.provider_id,
            model_id=binding.model_id,
            payload=payload,
            stage_run_id=stage_run_id,
            step_run_id=step_run_id,
        )
        try:
            response = gateway.invoke(request)
        except Exception as exc:  # noqa: BLE001 - record any provider failure
            invocation.fail(str(exc))
        else:
            contract_error = self._validate_structured_output(
                call_point, response.output, output_validator
            )
            if contract_error is not None:
                invocation.fail(contract_error, latency_ms=response.latency_ms)
            else:
                invocation.succeed(
                    output_snapshot=response.output,
                    latency_ms=response.latency_ms,
                    cost=response.cost,
                )

        self._invocations.append(invocation)
        return invocation

    @staticmethod
    def _validate_structured_output(
        call_point: ModelCallPoint,
        output: dict[str, object],
        output_validator: ContractValidator | None,
    ) -> str | None:
        """对要求结构化输出的调用点执行契约校验，返回错误信息或 None。"""
        if not call_point.requires_structured_output or output_validator is None:
            return None
        result = output_validator.validate_output(output)
        if result.valid:
            return None
        return f"output contract validation failed: {list(result.errors)}"
