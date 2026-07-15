"""PromptTemplateABTestService——提示词 A/B 测试服务（§17.7）。

固定模型与调用点，对同一组输入分别用提示词模板 A 与 B 渲染后调用模型，对比两个变体的
输出与指标（成功率、平均耗时、平均成本），裁决哪个提示词版本更优。每次调用都经
ModelInvocationService 记录 ModelInvocation，保证 A/B 实验同样可审计。

提示词渲染由 PromptTemplate 聚合负责（{{var}} 占位符填值）；渲染结果作为 prompt 写入
调用 payload。变体优劣依据成功率优先、再比平均耗时（越低越好）裁决，可按需扩展质量分。
"""
from dataclasses import dataclass

from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.application.model_governance.trial_service import ModelResolver
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.invocation import InvocationStatus, ModelInvocation
from manju.domain.prompt_template import PromptTemplate


@dataclass(frozen=True)
class VariantOutcome:
    """单个提示词变体在一组输入上的聚合结果。"""

    template_id: str
    version: int
    total: int
    success: int
    avg_latency_ms: float
    avg_cost: float
    invocation_ids: tuple[str, ...]

    @property
    def success_rate(self) -> float:
        return self.success / self.total if self.total else 0.0


@dataclass(frozen=True)
class ABTestReport:
    """A/B 测试报告：两变体结果与胜出者。"""

    variant_a: VariantOutcome
    variant_b: VariantOutcome
    winner_template_id: str | None
    winner_version: int | None


class PromptTemplateABTestService:
    """提示词 A/B 测试服务：同模型对比两个提示词版本。"""

    def __init__(
        self,
        resolver: ModelResolver,
        invocation_service: ModelInvocationService,
    ) -> None:
        self._resolver = resolver
        self._invocation_service = invocation_service

    def run(
        self,
        call_point: ModelCallPoint,
        model_id: str,
        variant_a: PromptTemplate,
        variant_b: PromptTemplate,
        inputs: list[dict[str, object]],
    ) -> ABTestReport:
        """对两提示词变体在同一组输入上各跑一轮，返回对比报告。

        model_id 必须可路由；inputs 中每项是供模板渲染的变量字典。
        """
        if not inputs:
            raise ValueError("inputs must not be empty")
        resolved = self._resolver.resolve(model_id)
        if resolved is None:
            raise ValueError(f"model {model_id} is not routable")
        binding = ModelBinding.create(call_point, resolved.provider, resolved.capability)

        outcome_a = self._run_variant(call_point, binding, resolved.gateway, variant_a, inputs)
        outcome_b = self._run_variant(call_point, binding, resolved.gateway, variant_b, inputs)
        winner = self._pick_winner(outcome_a, outcome_b)
        return ABTestReport(
            variant_a=outcome_a,
            variant_b=outcome_b,
            winner_template_id=winner.template_id if winner else None,
            winner_version=winner.version if winner else None,
        )

    def _run_variant(
        self,
        call_point: ModelCallPoint,
        binding: ModelBinding,
        gateway,
        template: PromptTemplate,
        inputs: list[dict[str, object]],
    ) -> VariantOutcome:
        invocations: list[ModelInvocation] = []
        for values in inputs:
            rendered = template.render(values)
            invocation = self._invocation_service.call(
                gateway=gateway,
                call_point=call_point,
                binding=binding,
                payload={"prompt": rendered},
            )
            invocations.append(invocation)

        total = len(invocations)
        successes = [i for i in invocations if i.status == InvocationStatus.SUCCEEDED]
        latencies = [i.latency_ms for i in successes if i.latency_ms is not None]
        avg_latency = sum(latencies) / len(latencies) if latencies else 0.0
        avg_cost = (
            sum(i.cost or 0.0 for i in successes) / len(successes) if successes else 0.0
        )
        return VariantOutcome(
            template_id=template.template_id,
            version=template.version,
            total=total,
            success=len(successes),
            avg_latency_ms=avg_latency,
            avg_cost=avg_cost,
            invocation_ids=tuple(i.id for i in invocations),
        )

    @staticmethod
    def _pick_winner(
        a: VariantOutcome, b: VariantOutcome
    ) -> VariantOutcome | None:
        """裁决胜出变体：成功率高者优先，相等则平均耗时低者优先；完全相同记为平局。"""
        if a.success_rate != b.success_rate:
            return a if a.success_rate > b.success_rate else b
        if a.avg_latency_ms != b.avg_latency_ms:
            return a if a.avg_latency_ms < b.avg_latency_ms else b
        return None
