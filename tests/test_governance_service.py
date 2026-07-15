"""ModelGovernanceService 与黄金参数测试（§17.7）。"""
from manju.application.model_governance.governance_service import ModelGovernanceService
from manju.domain.model_governance.golden import GoldenParameterSet
from manju.domain.model_governance.governance_stats import ScorecardWeights
from manju.domain.model_governance.invocation import ModelInvocation
from manju.domain.model_governance.selection import ModelSelectionPolicy


class _StubSource:
    def __init__(self, invocations: list[ModelInvocation]) -> None:
        self._invocations = invocations

    def list_for_call_point(self, call_point_id: str) -> list[ModelInvocation]:
        return [i for i in self._invocations if i.call_point_id == call_point_id]


def _ok(model, provider, latency, cost=0.0, output=None) -> ModelInvocation:
    inv = ModelInvocation.start(call_point_id="cp", provider_id=provider, model_id=model)
    inv.succeed(output_snapshot=output or {"text": f"{model}-out"}, latency_ms=latency, cost=cost)
    return inv


def _bad(model, provider) -> ModelInvocation:
    inv = ModelInvocation.start(call_point_id="cp", provider_id=provider, model_id=model)
    inv.fail("err")
    return inv


def _service(invocations) -> ModelGovernanceService:
    return ModelGovernanceService(_StubSource(invocations))


def test_stats_and_scorecards() -> None:
    service = _service([
        _ok("qwen-max", "bailian", 100.0, 0.01),
        _bad("qwen-max", "bailian"),
        _ok("claude", "aipro", 80.0, 0.02),
    ])
    cards = service.scorecards_for_call_point(
        "cp", quality_scores={"qwen-max": 6.0, "claude": 8.0},
        weights=ScorecardWeights(quality=1.0, stability=1.0),
    )
    assert cards[0].model_id == "claude"  # 质量高且成功率 100%
    by_model = {c.model_id: c for c in cards}
    assert by_model["qwen-max"].stats.failure_rate == 0.5


def test_compare_models_collects_sample_outputs() -> None:
    service = _service([
        _ok("qwen-max", "bailian", 100.0, output={"text": "a1"}),
        _ok("qwen-max", "bailian", 110.0, output={"text": "a2"}),
        _bad("qwen-max", "bailian"),
        _ok("claude", "aipro", 90.0, output={"text": "b1"}),
    ])
    rows = {r.model_id: r for r in service.compare_models("cp", sample_limit=5)}
    assert len(rows["qwen-max"].sample_outputs) == 2  # 仅成功调用的输出
    assert rows["qwen-max"].stats.total_calls == 3
    assert rows["claude"].sample_outputs == ({"text": "b1"},)


def test_compare_models_respects_sample_limit() -> None:
    service = _service([_ok("m", "p", 10.0, output={"text": str(i)}) for i in range(5)])
    rows = service.compare_models("cp", sample_limit=2)
    assert len(rows[0].sample_outputs) == 2


def test_select_default_model_filters_by_policy() -> None:
    service = _service([
        _ok("expensive", "bailian", 100.0, 1.0),
        _ok("cheap", "aipro", 100.0, 0.01),
    ])
    # 成本预算排除昂贵模型；质量相同则稳定性相同，cheap 满足预算
    policy = ModelSelectionPolicy(cost_budget=0.1)
    chosen = service.select_default_model(
        "cp", policy, quality_scores={"expensive": 9.0, "cheap": 5.0},
        weights=ScorecardWeights(quality=1.0),
    )
    assert chosen is not None
    assert chosen.model_id == "cheap"


def test_select_default_model_returns_none_when_all_fail_policy() -> None:
    service = _service([_ok("m", "p", 5000.0, 10.0)])
    policy = ModelSelectionPolicy(latency_budget_ms=100.0)
    assert service.select_default_model("cp", policy) is None


def test_distill_golden_first_and_next_version() -> None:
    service = _service([_ok("qwen-max", "bailian", 100.0, 0.01)])
    card = service.scorecards_for_call_point(
        "cp", quality_scores={"qwen-max": 8.0}
    )[0]

    golden = service.distill_golden(
        card, "cp", prompt_template_id="tpl-intent", prompt_version=2,
        parameters={"temperature": 0.7}, note="首版沉淀",
    )
    assert golden.version == 1
    assert golden.model_id == "qwen-max"
    assert golden.provider_id == "bailian"
    assert golden.parameters == {"temperature": 0.7}
    assert golden.comprehensive_score == card.comprehensive_score

    nxt = service.distill_golden(
        card, "cp", parameters={"temperature": 0.5}, previous=golden, note="调温"
    )
    assert nxt.version == 2
    assert nxt.call_point_id == "cp"
    assert nxt.parameters == {"temperature": 0.5}


def test_golden_parameter_set_validation() -> None:
    try:
        GoldenParameterSet.create(call_point_id="", provider_id="p", model_id="m")
    except ValueError as exc:
        assert "call_point_id" in str(exc)
    else:
        raise AssertionError("expected ValueError")
