"""ModelTrial——批量模型试用上下文的领域模型。

对应 §17.2。承载「同一调用点并行试用多个候选模型，记录每模型指标，按综合分排序，
选出最佳模型形成选择决策」的业务规则。迁移自 13-nextgen 的 model_trial_sessions /
model_trial_results 数据结构，但以充血聚合表达不变量：

- ModelTrialResult：单个候选模型的试用结果（实体，会话内子项）。
- ModelTrialSession：批量试用会话（聚合根），维护结果集合、综合评分与排序。
- ModelProbeResult：单模型单接口探测结果（实体，§17.4 调试用）。

领域层不依赖任何模型 SDK / HTTP / 环境变量，真实调用由 infrastructure 网关完成，
本层只接收并裁决结果。
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

from manju.domain.model_governance.values import Modality


@dataclass
class ModelTrialResult:
    """单个候选模型的试用结果。

    记录一次模型调用的输出与指标。成功结果 error 为 None；失败结果 error 非空且
    通常无有效输出。综合分 comprehensive_score 由会话依据评分权重计算后回填。
    """

    id: str
    model_id: str
    platform: str
    output: str | None = None
    output_type: str | None = None
    latency_ms: float = 0.0
    cost_cny: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    quality_score: float | None = None
    raw_response: dict[str, object] | None = None
    error: str | None = None
    comprehensive_score: float | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        model_id: str,
        platform: str,
        output: str | None = None,
        output_type: str | None = None,
        latency_ms: float = 0.0,
        cost_cny: float = 0.0,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        quality_score: float | None = None,
        raw_response: dict[str, object] | None = None,
        error: str | None = None,
    ) -> "ModelTrialResult":
        """工厂方法：创建一条试用结果。"""
        if not model_id:
            raise ValueError("model_id is required")
        return cls(
            id=str(uuid4()),
            model_id=model_id,
            platform=platform,
            output=output,
            output_type=output_type,
            latency_ms=latency_ms,
            cost_cny=cost_cny,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            quality_score=quality_score,
            raw_response=dict(raw_response) if raw_response else None,
            error=error,
        )

    @property
    def succeeded(self) -> bool:
        """是否成功：无错误信息即视为成功。"""
        return self.error is None


@dataclass
class ModelTrialSession:
    """批量模型试用会话（聚合根）。

    一次会话锁定一个调用点与模态，对一组候选模型并行试用，逐模型记录 ModelTrialResult。
    会话维护结果集合的一致性：同一模型不重复记录；可按综合分排序并选出最佳模型。
    """

    id: str
    call_point_id: str
    call_point_label: str
    modality: Modality
    input_text: str
    model_ids: tuple[str, ...]
    results: list[ModelTrialResult] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        call_point_id: str,
        call_point_label: str,
        modality: Modality,
        input_text: str,
        model_ids: list[str] | tuple[str, ...],
    ) -> "ModelTrialSession":
        """工厂方法：创建试用会话；候选模型不得为空且需唯一。"""
        ids = tuple(model_ids)
        if not call_point_id:
            raise ValueError("call_point_id is required")
        if not ids:
            raise ValueError("at least one model_id is required")
        if len(set(ids)) != len(ids):
            raise ValueError("model_ids must be unique")
        return cls(
            id=str(uuid4()),
            call_point_id=call_point_id,
            call_point_label=call_point_label,
            modality=modality,
            input_text=input_text,
            model_ids=ids,
        )

    def record_result(self, result: ModelTrialResult) -> None:
        """登记一条候选模型的试用结果。

        要求模型属于本会话候选集合，且同一模型不重复登记，以保证结果集合一致性。
        """
        if result.model_id not in self.model_ids:
            raise ValueError(f"model {result.model_id} is not a candidate of this session")
        if any(r.model_id == result.model_id for r in self.results):
            raise ValueError(f"result for model {result.model_id} already recorded")
        self.results.append(result)

    @property
    def is_complete(self) -> bool:
        """是否所有候选模型都已记录结果。"""
        return len(self.results) == len(self.model_ids)

    def successful_results(self) -> list[ModelTrialResult]:
        """返回成功的试用结果。"""
        return [r for r in self.results if r.succeeded]

    def score_results(
        self,
        quality_weight: float = 1.0,
        latency_weight: float = 0.0,
        cost_weight: float = 0.0,
    ) -> None:
        """按权重为每条成功结果计算综合分并回填 comprehensive_score。

        综合分 = quality_weight*质量分 - latency_weight*归一化耗时 - cost_weight*归一化成本。
        耗时与成本按本会话成功结果的最大值归一化到 [0,1]，避免量纲差异主导排序；
        失败结果不参与评分（comprehensive_score 保持 None）。
        """
        successful = self.successful_results()
        if not successful:
            return
        max_latency = max((r.latency_ms for r in successful), default=0.0) or 1.0
        max_cost = max((r.cost_cny for r in successful), default=0.0) or 1.0
        for result in successful:
            quality = result.quality_score or 0.0
            norm_latency = result.latency_ms / max_latency
            norm_cost = result.cost_cny / max_cost
            result.comprehensive_score = (
                quality_weight * quality
                - latency_weight * norm_latency
                - cost_weight * norm_cost
            )

    def ranked_results(self) -> list[ModelTrialResult]:
        """按综合分降序返回已评分的成功结果；未评分结果排在最后。"""
        scored = [r for r in self.successful_results() if r.comprehensive_score is not None]
        return sorted(scored, key=lambda r: r.comprehensive_score or 0.0, reverse=True)

    def best_result(self) -> ModelTrialResult | None:
        """返回综合分最高的结果；无可排序结果时返回 None。"""
        ranked = self.ranked_results()
        return ranked[0] if ranked else None


@dataclass
class ModelProbeResult:
    """单模型单接口探测结果（§17.4）。

    用于单模型单接口调试，保存请求/响应快照与各类错误，便于排查鉴权失败、
    结构解析失败与超时等问题。
    """

    id: str
    provider_id: str
    model_id: str
    modality: Modality
    request_snapshot: dict[str, object] = field(default_factory=dict)
    response_snapshot: dict[str, object] | None = None
    latency_ms: float = 0.0
    authentication_error: str | None = None
    schema_parse_error: str | None = None
    error: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def create(
        cls,
        provider_id: str,
        model_id: str,
        modality: Modality,
        request_snapshot: dict[str, object] | None = None,
    ) -> "ModelProbeResult":
        """工厂方法：创建探测结果，固化请求快照。"""
        if not provider_id or not model_id:
            raise ValueError("provider_id and model_id are required")
        return cls(
            id=str(uuid4()),
            provider_id=provider_id,
            model_id=model_id,
            modality=modality,
            request_snapshot=dict(request_snapshot or {}),
        )

    def succeed(self, response_snapshot: dict[str, object], latency_ms: float) -> None:
        """标记探测成功，记录响应快照与耗时。"""
        self.response_snapshot = dict(response_snapshot)
        self.latency_ms = latency_ms

    def fail_authentication(self, message: str, latency_ms: float = 0.0) -> None:
        """标记鉴权失败。"""
        self.authentication_error = message
        self.error = message
        self.latency_ms = latency_ms

    def fail_schema(self, message: str, latency_ms: float = 0.0) -> None:
        """标记响应结构解析失败。"""
        self.schema_parse_error = message
        self.error = message
        self.latency_ms = latency_ms

    def fail(self, message: str, latency_ms: float = 0.0) -> None:
        """标记一般性失败（网络/超时等）。"""
        self.error = message
        self.latency_ms = latency_ms

    @property
    def succeeded(self) -> bool:
        """是否探测成功：无任何错误即视为成功。"""
        return self.error is None
