"""ModelSelectionPolicy——承载成本/质量阈值的值对象。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class ModelSelectionPolicy:
    """模型选择策略：定义成本、耗时、成功率与质量分的阈值。"""

    cost_budget: float | None = None
    latency_budget_ms: float | None = None
    min_success_rate: float = 0.0
    min_quality_score: float = 0.0

    def cost_within_budget(self, avg_cost: float) -> bool:
        """平均成本是否在预算内；未设预算时总是通过。"""
        if self.cost_budget is None:
            return True
        return avg_cost <= self.cost_budget

    def latency_within_budget(self, avg_latency_ms: float) -> bool:
        """平均耗时是否在预算内；未设预算时总是通过。"""
        if self.latency_budget_ms is None:
            return True
        return avg_latency_ms <= self.latency_budget_ms

    def success_rate_acceptable(self, success_rate: float) -> bool:
        """成功率是否达到最低要求。"""
        return success_rate >= self.min_success_rate

    def quality_acceptable(self, quality_score: float) -> bool:
        """质量分是否达到最低要求。"""
        return quality_score >= self.min_quality_score
