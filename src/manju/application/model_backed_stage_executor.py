"""ModelBackedStageExecutor——经模型治理调用的阶段执行器。

把 StageExecutor 协议与 ModelInvocationService 打通：阶段执行时必经
ModelInvocationService 调用网关，因此每次阶段执行都会记录一条 ModelInvocation
（成功或失败），满足"每次模型调用都可追溯"的治理要求。

调用成功 → 阶段输出为模型输出快照；调用失败 → 阶段失败并带上错误信息。
"""
from collections.abc import Callable

from manju.application.contract_validator import ContractValidator
from manju.application.model_governance.gateways import ModelGateway
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.application.stage_executor import StageResult
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.invocation import InvocationStatus
from manju.domain.workflow import StageRun


class ModelBackedStageExecutor:
    """模型驱动的阶段执行器：每次执行都经 ModelInvocationService 记录调用。"""

    def __init__(
        self,
        stage_name: str,
        gateway: ModelGateway,
        call_point: ModelCallPoint,
        binding: ModelBinding,
        invocation_service: ModelInvocationService,
        requires_approval: bool = False,
        output_validator: ContractValidator | None = None,
        payload_builder: Callable[[dict[str, object]], dict[str, object]] | None = None,
    ) -> None:
        self.stage_name = stage_name
        self._gateway = gateway
        self._call_point = call_point
        self._binding = binding
        self._invocation_service = invocation_service
        self._requires_approval = requires_approval
        self._output_validator = output_validator
        self._payload_builder = payload_builder or (lambda snapshot: dict(snapshot))

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        """经模型治理调用网关执行阶段，据调用结果产出 StageResult。"""
        payload = self._payload_builder(input_snapshot)
        invocation = self._invocation_service.call(
            gateway=self._gateway,
            call_point=self._call_point,
            binding=self._binding,
            payload=payload,
            stage_run_id=stage_run.id,
            output_validator=self._output_validator,
        )

        if invocation.status != InvocationStatus.SUCCEEDED:
            return StageResult(
                output_snapshot={},
                error_message=invocation.error_message or "model invocation failed",
            )

        return StageResult(
            output_snapshot={
                "stage_name": self.stage_name,
                "stage_run_id": stage_run.id,
                "invocation_id": invocation.id,
                "model_output": invocation.output_snapshot,
            },
            requires_approval=self._requires_approval,
        )
