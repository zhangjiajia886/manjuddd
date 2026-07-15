"""ModelGovernanceService——模型治理读模型与决策服务（§17.7）。

聚合生产调用留痕（ModelInvocation）派生统计与综合分排序，提供：
- 成本/耗时/失败率统计与四维加权综合分排序（质量、稳定性、成本、延迟）。
- 同一调用点不同模型的横向对比（输出 + 指标并排）。
- 默认模型选择策略：在综合分排序基础上叠加 ModelSelectionPolicy 阈值过滤，选出推荐模型。
- 黄金参数沉淀：把选定模型固化为 GoldenParameterSet。

本服务是读模型 + 裁决，不直接发起模型调用；统计来源由 InvocationSource Port 提供，
解耦内存试用与持久化仓储两种数据来源。
"""
from dataclasses import dataclass
from typing import Protocol

from manju.domain.model_governance.golden import GoldenParameterSet
from manju.domain.model_governance.governance_stats import (
    ModelScorecard,
    ModelStats,
    ScorecardWeights,
    aggregate_stats,
    build_scorecards,
)
from manju.domain.model_governance.invocation import InvocationStatus, ModelInvocation
from manju.domain.model_governance.selection import ModelSelectionPolicy


class InvocationSource(Protocol):
    """调用留痕来源 Port：按调用点提供 ModelInvocation 列表。"""

    def list_for_call_point(self, call_point_id: str) -> list[ModelInvocation]:
        ...


@dataclass(frozen=True)
class ModelComparisonRow:
    """横向对比的一行：某模型在调用点下的输出样例与统计。"""

    model_id: str
    provider_id: str
    sample_outputs: tuple[dict[str, object], ...]
    stats: ModelStats


class ModelGovernanceService:
    """模型治理服务：统计、对比、默认选择与黄金参数沉淀。"""

    def __init__(self, source: InvocationSource) -> None:
        self._source = source

    def stats_for_call_point(self, call_point_id: str) -> list[ModelStats]:
        """返回某调用点下按模型聚合的成本/耗时/失败率统计。"""
        return aggregate_stats(self._source.list_for_call_point(call_point_id))

    def scorecards_for_call_point(
        self,
        call_point_id: str,
        quality_scores: dict[str, float] | None = None,
        weights: ScorecardWeights | None = None,
    ) -> list[ModelScorecard]:
        """返回某调用点的四维加权综合分排序（降序）。"""
        stats = self.stats_for_call_point(call_point_id)
        return build_scorecards(stats, quality_scores=quality_scores, weights=weights)

    def compare_models(
        self, call_point_id: str, sample_limit: int = 3
    ) -> list[ModelComparisonRow]:
        """同一调用点不同模型输出横向对比：每模型给出若干成功输出样例与统计。"""
        invocations = self._source.list_for_call_point(call_point_id)
        stats_map = {s.model_id: s for s in aggregate_stats(invocations)}

        samples: dict[str, list[dict[str, object]]] = {}
        providers: dict[str, str] = {}
        for inv in invocations:
            providers.setdefault(inv.model_id, inv.provider_id)
            if inv.status == InvocationStatus.SUCCEEDED and inv.output_snapshot is not None:
                bucket = samples.setdefault(inv.model_id, [])
                if len(bucket) < sample_limit:
                    bucket.append(dict(inv.output_snapshot))

        rows = [
            ModelComparisonRow(
                model_id=model_id,
                provider_id=providers[model_id],
                sample_outputs=tuple(samples.get(model_id, [])),
                stats=stats_map[model_id],
            )
            for model_id in stats_map
        ]
        rows.sort(key=lambda r: (r.provider_id, r.model_id))
        return rows

    def select_default_model(
        self,
        call_point_id: str,
        policy: ModelSelectionPolicy,
        quality_scores: dict[str, float] | None = None,
        weights: ScorecardWeights | None = None,
    ) -> ModelScorecard | None:
        """默认模型选择策略：综合分排序后取首个满足策略阈值的模型。

        阈值校验包含成本预算、耗时预算、最低成功率与最低质量分；全部不满足时返回 None。
        """
        cards = self.scorecards_for_call_point(
            call_point_id, quality_scores=quality_scores, weights=weights
        )
        for card in cards:
            stats = card.stats
            if not policy.cost_within_budget(stats.avg_cost):
                continue
            if not policy.latency_within_budget(stats.avg_latency_ms):
                continue
            if not policy.success_rate_acceptable(stats.success_rate):
                continue
            if not policy.quality_acceptable(card.quality_score):
                continue
            return card
        return None

    @staticmethod
    def distill_golden(
        card: ModelScorecard,
        call_point_id: str,
        prompt_template_id: str | None = None,
        prompt_version: int | None = None,
        parameters: dict[str, object] | None = None,
        source_decision_id: str | None = None,
        note: str = "",
        previous: GoldenParameterSet | None = None,
    ) -> GoldenParameterSet:
        """据记分卡沉淀黄金参数；提供 previous 时生成下一版，否则首版。"""
        if previous is not None:
            return previous.next_version(
                provider_id=card.stats.provider_id,
                model_id=card.model_id,
                prompt_template_id=prompt_template_id,
                prompt_version=prompt_version,
                parameters=parameters,
                source_decision_id=source_decision_id,
                comprehensive_score=card.comprehensive_score,
                note=note,
            )
        return GoldenParameterSet.create(
            call_point_id=call_point_id,
            provider_id=card.stats.provider_id,
            model_id=card.model_id,
            prompt_template_id=prompt_template_id,
            prompt_version=prompt_version,
            parameters=parameters,
            source_decision_id=source_decision_id,
            comprehensive_score=card.comprehensive_score,
            note=note,
        )
