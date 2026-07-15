"""GoldenCaseReplayService——黄金样本回放服务（§17.7）。

对某调用点的黄金输入样本执行回放：
- dry 模式：不调用模型，仅回放基线输出，绝不产生 ModelInvocation。
- live 模式：经 ModelResolver + ModelInvocationService 真实调用模型，记录一条新的
  ModelInvocation，并将输出与基线比对。

服务复用批量评测的 ModelResolver（model_id → provider/capability/gateway）与
ModelInvocationService，保证 live 回放与生产调用走同一条留痕路径。
"""
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.application.model_governance.trial_service import ModelResolver
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.golden_case import (
    GoldenCase,
    ReplayMode,
    ReplayResult,
)
from manju.domain.model_governance.invocation import InvocationStatus


class GoldenCaseReplayService:
    """黄金样本回放服务：支持 dry/live 两种回放模式。"""

    def __init__(
        self,
        resolver: ModelResolver,
        invocation_service: ModelInvocationService,
    ) -> None:
        self._resolver = resolver
        self._invocation_service = invocation_service

    def replay(
        self,
        case: GoldenCase,
        mode: ReplayMode,
        call_point: ModelCallPoint,
        model_id: str | None = None,
    ) -> ReplayResult:
        """回放单个黄金样本。

        dry 模式直接回放基线，不需要 model_id；live 模式必须提供 model_id 且能被解析，
        否则抛错（回放无法在无可调用模型时进行真实调用）。
        """
        if case.call_point_id != call_point.call_point_id:
            raise ValueError("case does not belong to this call point")

        if mode == ReplayMode.DRY:
            return ReplayResult.dry(case)

        if not model_id:
            raise ValueError("live replay requires a model_id")
        resolved = self._resolver.resolve(model_id)
        if resolved is None:
            raise ValueError(f"model {model_id} is not routable")

        binding = ModelBinding.create(call_point, resolved.provider, resolved.capability)
        invocation = self._invocation_service.call(
            gateway=resolved.gateway,
            call_point=call_point,
            binding=binding,
            payload=case.input_payload,
        )
        if invocation.status != InvocationStatus.SUCCEEDED:
            return ReplayResult(
                case_id=case.id,
                call_point_id=case.call_point_id,
                mode=ReplayMode.LIVE,
                model_invoked=True,
                output=None,
                baseline_output=(
                    dict(case.baseline_output) if case.baseline_output is not None else None
                ),
                invocation_id=invocation.id,
                matches_baseline=None,
            )
        return ReplayResult.live(
            case=case,
            output=dict(invocation.output_snapshot or {}),
            invocation_id=invocation.id,
        )

    def replay_all(
        self,
        cases: list[GoldenCase],
        mode: ReplayMode,
        call_point: ModelCallPoint,
        model_id: str | None = None,
    ) -> list[ReplayResult]:
        """批量回放一组黄金样本。"""
        return [self.replay(case, mode, call_point, model_id) for case in cases]
