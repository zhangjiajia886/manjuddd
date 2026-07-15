"""模型治理统计与综合分排序的领域模型（§17.7）。

基于一组 ModelInvocation（生产调用留痕）按模型聚合统计，并提供四维加权综合分排序：
质量、稳定性（成功率）、成本、延迟。统计是只读派生模型，不持有 ModelInvocation 聚合，
仅消费其指标快照，故放在领域层作为纯函数式裁决，不引入任何基础设施依赖。

归一化口径：成本与延迟按候选集合内最大值归一化到 [0,1] 后反向计入综合分（越低越好），
质量与稳定性正向计入；权重由 ScorecardWeights 配置，便于不同调用点采用不同偏好。
"""
from dataclasses import dataclass

from manju.domain.model_governance.invocation import InvocationStatus, ModelInvocation


@dataclass(frozen=True)
class ModelStats:
    """单个模型在某调用点下的聚合统计（只读派生）。"""

    model_id: str
    provider_id: str
    total_calls: int
    success_calls: int
    failed_calls: int
    avg_latency_ms: float
    total_cost: float
    avg_cost: float

    @property
    def success_rate(self) -> float:
        """成功率（稳定性）：成功调用占比；无调用记为 0。"""
        if self.total_calls == 0:
            return 0.0
        return self.success_calls / self.total_calls

    @property
    def failure_rate(self) -> float:
        """失败率：失败调用占比。"""
        if self.total_calls == 0:
            return 0.0
        return self.failed_calls / self.total_calls


@dataclass(frozen=True)
class ScorecardWeights:
    """综合分四维权重：质量与稳定性正向，成本与延迟反向。"""

    quality: float = 1.0
    stability: float = 1.0
    cost: float = 0.0
    latency: float = 0.0


@dataclass(frozen=True)
class ModelScorecard:
    """模型综合记分卡：统计 + 质量分 + 综合分。"""

    stats: ModelStats
    quality_score: float
    comprehensive_score: float

    @property
    def model_id(self) -> str:
        return self.stats.model_id


def aggregate_stats(invocations: list[ModelInvocation]) -> list[ModelStats]:
    """按 (provider_id, model_id) 聚合调用统计。

    平均耗时仅计入有 latency_ms 的调用；平均成本按总调用数计（缺失成本视为 0）。
    """
    buckets: dict[tuple[str, str], list[ModelInvocation]] = {}
    for inv in invocations:
        buckets.setdefault((inv.provider_id, inv.model_id), []).append(inv)

    stats: list[ModelStats] = []
    for (provider_id, model_id), group in buckets.items():
        total = len(group)
        success = sum(1 for i in group if i.status == InvocationStatus.SUCCEEDED)
        failed = sum(1 for i in group if i.status == InvocationStatus.FAILED)
        latencies = [i.latency_ms for i in group if i.latency_ms is not None]
        avg_latency = sum(latencies) / len(latencies) if latencies else 0.0
        total_cost = sum(i.cost or 0.0 for i in group)
        avg_cost = total_cost / total if total else 0.0
        stats.append(ModelStats(
            model_id=model_id, provider_id=provider_id, total_calls=total,
            success_calls=success, failed_calls=failed, avg_latency_ms=avg_latency,
            total_cost=total_cost, avg_cost=avg_cost,
        ))
    stats.sort(key=lambda s: (s.provider_id, s.model_id))
    return stats


def build_scorecards(
    stats: list[ModelStats],
    quality_scores: dict[str, float] | None = None,
    weights: ScorecardWeights | None = None,
) -> list[ModelScorecard]:
    """据统计与外部质量分计算四维加权综合分，按综合分降序返回。

    quality_scores 以 model_id 为键提供质量分（如来自试用人工/自动评分），缺失记 0。
    成本与延迟按候选集合内最大值归一化后反向计入，避免量纲差异主导排序。
    """
    if not stats:
        return []
    qmap = quality_scores or {}
    w = weights or ScorecardWeights()
    max_latency = max((s.avg_latency_ms for s in stats), default=0.0) or 1.0
    max_cost = max((s.avg_cost for s in stats), default=0.0) or 1.0

    cards: list[ModelScorecard] = []
    for s in stats:
        quality = qmap.get(s.model_id, 0.0)
        norm_latency = s.avg_latency_ms / max_latency
        norm_cost = s.avg_cost / max_cost
        comprehensive = (
            w.quality * quality
            + w.stability * s.success_rate
            - w.cost * norm_cost
            - w.latency * norm_latency
        )
        cards.append(ModelScorecard(
            stats=s, quality_score=quality, comprehensive_score=comprehensive,
        ))
    cards.sort(key=lambda c: c.comprehensive_score, reverse=True)
    return cards
