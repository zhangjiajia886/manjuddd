"""基于 ModelSelectionPolicy 阈值的绑定评估。

结构性绑定规则（供应商禁用、模态不匹配、参考图、异步轮询）由 ModelBinding.create 强制。
本服务基于实际观测到的 ModelInvocation，评估候选模型在调用点选择策略下的统计阈值
（成本 / 耗时 / 成功率 / 质量）。
"""
from dataclasses import dataclass

from manju.domain.model_governance.callpoint import ModelCallPoint
from manju.domain.model_governance.invocation import (
    InvocationStatus,
    ModelInvocation,
)


@dataclass(frozen=True)
class BindingEvaluation:
    """绑定评估结果：是否合格及各项统计指标。"""

    eligible: bool
    avg_cost: float
    avg_latency_ms: float
    success_rate: float
    avg_quality: float
    violations: tuple[str, ...] = ()


class BindingEvaluator:
    """绑定评估器：根据调用点选择策略与调用统计判断候选模型是否合格。"""

    def evaluate(
        self,
        call_point: ModelCallPoint,
        invocations: list[ModelInvocation],
        quality_scores: list[float] | None = None,
    ) -> BindingEvaluation:
        """统计成功调用的平均成本/耗时/成功率/质量，并与策略阈值逐项比较。"""
        policy = call_point.selection_policy
        total = len(invocations)
        succeeded = [i for i in invocations if i.status == InvocationStatus.SUCCEEDED]

        success_rate = len(succeeded) / total if total else 0.0
        avg_cost = (
            sum(i.cost or 0.0 for i in succeeded) / len(succeeded) if succeeded else 0.0
        )
        avg_latency_ms = (
            sum(i.latency_ms or 0.0 for i in succeeded) / len(succeeded)
            if succeeded
            else 0.0
        )
        scores = quality_scores or []
        avg_quality = sum(scores) / len(scores) if scores else 0.0

        violations: list[str] = []
        if not policy.cost_within_budget(avg_cost):
            violations.append(f"avg_cost {avg_cost} exceeds budget {policy.cost_budget}")
        if not policy.latency_within_budget(avg_latency_ms):
            violations.append(
                f"avg_latency {avg_latency_ms} exceeds budget {policy.latency_budget_ms}"
            )
        if not policy.success_rate_acceptable(success_rate):
            violations.append(
                f"success_rate {success_rate} below minimum {policy.min_success_rate}"
            )
        if scores and not policy.quality_acceptable(avg_quality):
            violations.append(
                f"avg_quality {avg_quality} below minimum {policy.min_quality_score}"
            )

        return BindingEvaluation(
            eligible=not violations,
            avg_cost=avg_cost,
            avg_latency_ms=avg_latency_ms,
            success_rate=success_rate,
            avg_quality=avg_quality,
            violations=tuple(violations),
        )
