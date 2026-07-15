"""ModelTrialService 应用服务测试（§17.3）。"""
import pytest

from manju.application.model_governance.fake_gateways import FakeLLMGateway
from manju.application.model_governance.gateways import GatewayRequest, GatewayResponse
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.application.model_governance.trial_service import (
    ModelResolver,
    ModelTrialService,
    ResolvedModel,
    ScoreWeights,
)
from manju.domain.model_governance.callpoint import ModelCallPoint
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.values import Modality, OutputType


class _FakeResolver:
    """测试解析器：按预置映射把 model_id 解析为供应商/能力/网关。"""

    def __init__(self) -> None:
        self._map: dict[str, ResolvedModel] = {}

    def register(self, model_id: str, provider_id: str, gateway, latency_ms=12.0) -> None:
        provider = ModelProvider.create(provider_id=provider_id, name=provider_id)
        capability = ModelCapability.create(
            model_id=model_id, provider_id=provider_id, modality=Modality.TEXT,
            output_types={OutputType.TEXT},
        )
        self._map[model_id] = ResolvedModel(provider=provider, capability=capability, gateway=gateway)

    def resolve(self, model_id: str) -> ResolvedModel | None:
        return self._map.get(model_id)


def _call_point() -> ModelCallPoint:
    return ModelCallPoint.create(
        call_point_id="intent_classify", name="意图分析", modality=Modality.TEXT,
    )


def _service(resolver: ModelResolver) -> tuple[ModelTrialService, ModelInvocationService]:
    inv = ModelInvocationService()
    return ModelTrialService(resolver=resolver, invocation_service=inv), inv


def test_run_trial_records_results_and_invocations() -> None:
    resolver = _FakeResolver()
    resolver.register("qwen-max", "bailian", FakeLLMGateway())
    resolver.register("claude-opus-4-6", "aipro", FakeLLMGateway(latency_ms=50.0, cost=0.05))
    service, inv = _service(resolver)

    session = service.run_trial(
        call_point_id="intent_classify", call_point_label="意图分析",
        call_point=_call_point(), input_text="龙傲天穿越末世",
        model_ids=["qwen-max", "claude-opus-4-6"],
    )

    assert session.is_complete
    assert len(session.results) == 2
    # 每个模型同步生成一条 ModelInvocation
    assert len(inv.invocations) == 2
    for r in session.results:
        assert r.succeeded
        assert r.output is not None
        assert r.platform in {"bailian", "aipro"}


def test_run_trial_marks_unresolved_model_as_failed() -> None:
    resolver = _FakeResolver()
    resolver.register("qwen-max", "bailian", FakeLLMGateway())
    service, inv = _service(resolver)

    session = service.run_trial(
        call_point_id="intent_classify", call_point_label="意图分析",
        call_point=_call_point(), input_text="x",
        model_ids=["qwen-max", "ghost-model"],
    )

    ghost = next(r for r in session.results if r.model_id == "ghost-model")
    assert ghost.succeeded is False
    assert "not routable" in ghost.error
    # 不可路由的模型不产生 ModelInvocation
    assert len(inv.invocations) == 1


def test_run_trial_records_failed_call() -> None:
    resolver = _FakeResolver()
    resolver.register("bad-model", "bailian", FakeLLMGateway(fail=True))
    service, inv = _service(resolver)

    session = service.run_trial(
        call_point_id="intent_classify", call_point_label="l",
        call_point=_call_point(), input_text="x", model_ids=["bad-model"],
    )
    result = session.results[0]
    assert result.succeeded is False
    # 失败调用仍记录 ModelInvocation
    assert len(inv.invocations) == 1
    assert inv.invocations[0].status.value == "failed"


def test_manual_score_and_select_best_then_build_binding() -> None:
    resolver = _FakeResolver()
    # 用 responder 让两个模型产出可区分的输出
    g1 = FakeLLMGateway(responder=lambda req: {"text": "out-a"})
    g2 = FakeLLMGateway(responder=lambda req: {"text": "out-b"})
    resolver.register("qwen-max", "bailian", g1)
    resolver.register("claude-opus-4-6", "aipro", g2)
    service, _ = _service(resolver)

    session = service.run_trial(
        call_point_id="intent_classify", call_point_label="l",
        call_point=_call_point(), input_text="x",
        model_ids=["qwen-max", "claude-opus-4-6"],
    )
    # 人工评分：claude 更高
    service.apply_manual_score(session, "qwen-max", 7.0)
    service.apply_manual_score(session, "claude-opus-4-6", 9.0)

    decision = service.select_best(session, reason="人工评测最优")
    assert decision.model_id == "claude-opus-4-6"
    assert decision.trial_session_id == session.id
    assert decision.comprehensive_score == pytest.approx(9.0)

    # 据决策构造生产绑定
    resolved = resolver.resolve("claude-opus-4-6")
    binding = service.build_binding_from_decision(
        decision, _call_point(), resolved.provider, resolved.capability, is_default=True,
    )
    assert binding.model_id == "claude-opus-4-6"
    assert binding.is_default is True

    wf_binding = service.build_workflow_binding("wr-1", binding)
    assert wf_binding.binding_snapshot["model_id"] == "claude-opus-4-6"


def test_latency_weight_can_flip_selection() -> None:
    resolver = _FakeResolver()
    resolver.register("fast", "bailian", FakeLLMGateway(latency_ms=10.0))
    resolver.register("slow", "aipro", FakeLLMGateway(latency_ms=500.0))
    service, _ = _service(resolver)

    session = service.run_trial(
        call_point_id="intent_classify", call_point_label="l",
        call_point=_call_point(), input_text="x", model_ids=["fast", "slow"],
        score_weights=ScoreWeights(quality=0.0, latency=1.0),
    )
    # 质量权重为 0、惩罚耗时，低延迟模型应当胜出
    assert session.best_result().model_id == "fast"
