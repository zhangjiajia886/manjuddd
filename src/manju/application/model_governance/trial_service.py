"""ModelTrialService——批量模型评测应用服务（§17.3）。

编排「同一调用点并行试用多个候选模型」：为每个候选模型解析网关并发起调用，
每次调用经 ModelInvocationService 记录 ModelInvocation，将结果汇集进 ModelTrialSession
聚合。支持自动/人工评分、按综合分排序、选出最佳模型形成 ModelSelectionDecision，
并据此写入生产绑定 ModelBinding（及可选的工作流级 WorkflowModelBinding）。

并行采用线程池：网关调用是 I/O 密集（HTTP/轮询），线程池可在不引入 async 的前提下
显著降低批量试用的总耗时，与 13-nextgen 的 Promise.allSettled 语义对齐。
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Protocol

from manju.application.model_governance.gateways import GatewayRequest, ModelGateway
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.domain.model_governance.callpoint import (
    ModelBinding,
    ModelCallPoint,
    WorkflowModelBinding,
)
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.decision import ModelSelectionDecision
from manju.domain.model_governance.invocation import InvocationStatus
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.trial import ModelTrialResult, ModelTrialSession


@dataclass(frozen=True)
class ResolvedModel:
    """候选模型的解析结果：用于发起调用所需的供应商、能力与网关。"""

    provider: ModelProvider
    capability: ModelCapability
    gateway: ModelGateway


class ModelResolver(Protocol):
    """候选模型解析 Port：由 model_id 解析出供应商、能力与对应网关。

    返回 None 表示该模型不可路由（未配置供应商/能力/网关），服务将其记为失败结果。
    """

    def resolve(self, model_id: str) -> ResolvedModel | None:
        ...


@dataclass(frozen=True)
class ScoreWeights:
    """综合分权重：质量正向，耗时与成本反向（归一化后加权）。"""

    quality: float = 1.0
    latency: float = 0.0
    cost: float = 0.0


class ModelTrialService:
    """批量模型评测服务：并行试用候选模型并汇集为 ModelTrialSession。"""

    def __init__(
        self,
        resolver: ModelResolver,
        invocation_service: ModelInvocationService,
        max_workers: int = 8,
    ) -> None:
        self._resolver = resolver
        self._invocation_service = invocation_service
        self._max_workers = max_workers

    def run_trial(
        self,
        call_point_id: str,
        call_point_label: str,
        call_point: ModelCallPoint,
        input_text: str,
        model_ids: list[str],
        score_weights: ScoreWeights | None = None,
    ) -> ModelTrialSession:
        """对一组候选模型并行试用，登记结果并按综合分评分。

        call_point 用于构造 ModelInvocation 所需的调用点上下文；调用点 id 必须与
        call_point_id 一致。每个模型一条 ModelTrialResult；可路由的模型经网关真实调用，
        不可路由的模型记为失败结果。
        """
        session = ModelTrialSession.create(
            call_point_id=call_point_id,
            call_point_label=call_point_label,
            modality=call_point.modality,
            input_text=input_text,
            model_ids=model_ids,
        )

        payload: dict[str, object] = {"input_text": input_text}
        with ThreadPoolExecutor(max_workers=self._max_workers) as pool:
            results = list(
                pool.map(
                    lambda mid: self._trial_one(call_point, mid, payload),
                    session.model_ids,
                )
            )
        for result in results:
            session.record_result(result)

        weights = score_weights or ScoreWeights()
        session.score_results(
            quality_weight=weights.quality,
            latency_weight=weights.latency,
            cost_weight=weights.cost,
        )
        return session

    def _trial_one(
        self,
        call_point: ModelCallPoint,
        model_id: str,
        payload: dict[str, object],
    ) -> ModelTrialResult:
        """试用单个候选模型：解析网关→经 InvocationService 调用→转为试用结果。"""
        resolved = self._resolver.resolve(model_id)
        if resolved is None:
            return ModelTrialResult.create(
                model_id=model_id, platform="unresolved",
                error=f"model {model_id} is not routable",
            )

        binding = ModelBinding.create(call_point, resolved.provider, resolved.capability)
        invocation = self._invocation_service.call(
            gateway=resolved.gateway,
            call_point=call_point,
            binding=binding,
            payload=payload,
        )

        if invocation.status != InvocationStatus.SUCCEEDED:
            return ModelTrialResult.create(
                model_id=model_id, platform=resolved.provider.provider_id,
                latency_ms=invocation.latency_ms or 0.0,
                error=invocation.error_message or "model call failed",
                raw_response=dict(invocation.output_snapshot or {}) or None,
            )

        output_snapshot = invocation.output_snapshot or {}
        return ModelTrialResult.create(
            model_id=model_id, platform=resolved.provider.provider_id,
            output=self._extract_output(output_snapshot),
            output_type=str(output_snapshot.get("output_type")) if output_snapshot.get("output_type") else None,
            latency_ms=invocation.latency_ms or 0.0,
            cost_cny=invocation.cost or 0.0,
            prompt_tokens=int(output_snapshot.get("prompt_tokens", 0) or 0),
            completion_tokens=int(output_snapshot.get("completion_tokens", 0) or 0),
            raw_response=dict(output_snapshot),
        )

    @staticmethod
    def _extract_output(output_snapshot: dict[str, object]) -> str | None:
        """从网关输出快照提取可读输出文本（兼容 text / image_uri 等字段）。"""
        for key in ("text", "output", "image_uri", "video_uri", "audio_uri"):
            value = output_snapshot.get(key)
            if isinstance(value, str) and value:
                return value
        return None

    def apply_manual_score(
        self, session: ModelTrialSession, model_id: str, score: float,
        score_weights: ScoreWeights | None = None,
    ) -> None:
        """为指定模型结果写入人工评分并重算综合分。"""
        for result in session.results:
            if result.model_id == model_id:
                result.quality_score = score
                break
        else:
            raise ValueError(f"no result for model {model_id}")
        weights = score_weights or ScoreWeights()
        session.score_results(
            quality_weight=weights.quality,
            latency_weight=weights.latency,
            cost_weight=weights.cost,
        )

    def select_best(
        self, session: ModelTrialSession, reason: str = "综合分最高", decided_by: str | None = None,
    ) -> ModelSelectionDecision:
        """选出综合分最高的结果形成选择决策；无可排序结果时报错。"""
        best = session.best_result()
        if best is None:
            raise ValueError("no rankable result to select from")
        return ModelSelectionDecision.create(
            call_point_id=session.call_point_id,
            provider_id=best.platform,
            model_id=best.model_id,
            trial_session_id=session.id,
            trial_result_id=best.id,
            comprehensive_score=best.comprehensive_score,
            reason=reason,
            decided_by=decided_by,
        )

    def build_binding_from_decision(
        self,
        decision: ModelSelectionDecision,
        call_point: ModelCallPoint,
        provider: ModelProvider,
        capability: ModelCapability,
        is_default: bool = True,
    ) -> ModelBinding:
        """据选择决策构造生产绑定；领域层校验绑定合法性。"""
        return ModelBinding.create(call_point, provider, capability, is_default=is_default)

    @staticmethod
    def build_workflow_binding(workflow_run_id: str, binding: ModelBinding) -> WorkflowModelBinding:
        """据生产绑定构造工作流级绑定快照。"""
        return WorkflowModelBinding.from_binding(workflow_run_id, binding)
