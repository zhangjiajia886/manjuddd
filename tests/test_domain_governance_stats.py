"""模型治理统计与综合分排序领域测试（§17.7）。"""
from manju.domain.model_governance.governance_stats import (
    ScorecardWeights,
    aggregate_stats,
    build_scorecards,
)
from manju.domain.model_governance.invocation import ModelInvocation


def _succeeded(provider, model, latency, cost=0.0) -> ModelInvocation:
    inv = ModelInvocation.start(
        call_point_id="cp", provider_id=provider, model_id=model,
    )
    inv.succeed(output_snapshot={"text": "ok"}, latency_ms=latency, cost=cost)
    return inv


def _failed(provider, model) -> ModelInvocation:
    inv = ModelInvocation.start(call_point_id="cp", provider_id=provider, model_id=model)
    inv.fail("boom")
    return inv


def test_aggregate_stats_computes_rates_and_averages() -> None:
    invocations = [
        _succeeded("bailian", "qwen-max", 100.0, 0.01),
        _succeeded("bailian", "qwen-max", 300.0, 0.03),
        _failed("bailian", "qwen-max"),
        _succeeded("aipro", "claude", 50.0, 0.10),
    ]
    stats = {s.model_id: s for s in aggregate_stats(invocations)}

    qwen = stats["qwen-max"]
    assert qwen.total_calls == 3
    assert qwen.success_calls == 2
    assert qwen.failed_calls == 1
    assert qwen.success_rate == 2 / 3
    assert qwen.failure_rate == 1 / 3
    # 平均耗时仅计入有 latency 的调用（失败调用 latency=None 不计）
    assert qwen.avg_latency_ms == 200.0
    # 平均成本按总调用数计（失败调用成本 0）
    assert qwen.total_cost == 0.04
    assert qwen.avg_cost == 0.04 / 3

    claude = stats["claude"]
    assert claude.success_rate == 1.0
    assert claude.failure_rate == 0.0


def test_build_scorecards_ranks_by_comprehensive_score() -> None:
    stats = aggregate_stats([
        _succeeded("bailian", "qwen-max", 100.0, 0.01),
        _succeeded("aipro", "claude", 100.0, 0.01),
    ])
    cards = build_scorecards(
        stats, quality_scores={"qwen-max": 7.0, "claude": 9.0},
        weights=ScorecardWeights(quality=1.0, stability=1.0),
    )
    # claude 质量更高，综合分更高，排第一
    assert cards[0].model_id == "claude"
    assert cards[0].comprehensive_score > cards[1].comprehensive_score


def test_build_scorecards_penalizes_cost_and_latency() -> None:
    stats = aggregate_stats([
        _succeeded("bailian", "cheap-fast", 10.0, 0.001),
        _succeeded("aipro", "pricey-slow", 1000.0, 1.0),
    ])
    # 质量权重为 0，仅惩罚成本与延迟，低成本低延迟模型应胜出
    cards = build_scorecards(
        stats, quality_scores={},
        weights=ScorecardWeights(quality=0.0, stability=0.0, cost=1.0, latency=1.0),
    )
    assert cards[0].model_id == "cheap-fast"


def test_stability_weight_rewards_success_rate() -> None:
    stats = aggregate_stats([
        _succeeded("bailian", "stable", 100.0),
        _succeeded("bailian", "stable", 100.0),
        _succeeded("aipro", "flaky", 100.0),
        _failed("aipro", "flaky"),
    ])
    cards = build_scorecards(
        stats, weights=ScorecardWeights(quality=0.0, stability=1.0),
    )
    assert cards[0].model_id == "stable"
    assert cards[0].stats.success_rate == 1.0


def test_build_scorecards_empty() -> None:
    assert build_scorecards([]) == []
