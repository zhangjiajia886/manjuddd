"""Golden Case 与 dry/live 回放测试（§17.7）。"""
import pytest

from manju.application.model_governance.fake_gateways import FakeLLMGateway
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.application.model_governance.replay_service import GoldenCaseReplayService
from manju.application.model_governance.trial_service import ResolvedModel
from manju.domain.model_governance.callpoint import ModelCallPoint
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.golden_case import GoldenCase, ReplayMode
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.values import Modality, OutputType


class _Resolver:
    def __init__(self) -> None:
        self._map = {}

    def register(self, model_id, provider_id, gateway) -> None:
        provider = ModelProvider.create(provider_id=provider_id, name=provider_id)
        capability = ModelCapability.create(
            model_id=model_id, provider_id=provider_id, modality=Modality.TEXT,
            output_types={OutputType.TEXT},
        )
        self._map[model_id] = ResolvedModel(provider=provider, capability=capability, gateway=gateway)

    def resolve(self, model_id):
        return self._map.get(model_id)


def _call_point() -> ModelCallPoint:
    return ModelCallPoint.create(
        call_point_id="intent_classify", name="意图分析", modality=Modality.TEXT,
    )


def test_golden_case_create_and_baseline() -> None:
    case = GoldenCase.create(
        call_point_id="intent_classify", name="末世样本",
        input_payload={"prompt": "龙傲天穿越末世"}, tags=["末世"],
    )
    assert case.baseline_output is None
    case.set_baseline({"text": "题材=末世"})
    assert case.baseline_output == {"text": "题材=末世"}
    assert case.tags == ("末世",)


def test_dry_replay_does_not_invoke_model() -> None:
    inv = ModelInvocationService()
    service = GoldenCaseReplayService(_Resolver(), inv)
    case = GoldenCase.create(
        call_point_id="intent_classify", name="s", baseline_output={"text": "base"}
    )
    result = service.replay(case, ReplayMode.DRY, _call_point())

    assert result.mode == ReplayMode.DRY
    assert result.model_invoked is False
    assert result.output == {"text": "base"}
    # dry 回放绝不产生 ModelInvocation
    assert len(inv.invocations) == 0


def test_live_replay_records_invocation() -> None:
    inv = ModelInvocationService()
    resolver = _Resolver()
    resolver.register("qwen-max", "bailian", FakeLLMGateway())
    service = GoldenCaseReplayService(resolver, inv)
    case = GoldenCase.create(
        call_point_id="intent_classify", name="s", input_payload={"prompt": "x"}
    )
    result = service.replay(case, ReplayMode.LIVE, _call_point(), model_id="qwen-max")

    assert result.mode == ReplayMode.LIVE
    assert result.model_invoked is True
    assert result.output is not None
    assert result.invocation_id is not None
    # live 回放记录一条新的 ModelInvocation
    assert len(inv.invocations) == 1


def test_live_replay_matches_baseline() -> None:
    inv = ModelInvocationService()
    resolver = _Resolver()
    resolver.register("qwen-max", "bailian", FakeLLMGateway(
        responder=lambda req: {"text": "fixed"}
    ))
    service = GoldenCaseReplayService(resolver, inv)
    case = GoldenCase.create(
        call_point_id="intent_classify", name="s", baseline_output={"text": "fixed"}
    )
    result = service.replay(case, ReplayMode.LIVE, _call_point(), model_id="qwen-max")
    assert result.matches_baseline is True


def test_live_replay_requires_model_id() -> None:
    service = GoldenCaseReplayService(_Resolver(), ModelInvocationService())
    case = GoldenCase.create(call_point_id="intent_classify", name="s")
    with pytest.raises(ValueError, match="model_id"):
        service.replay(case, ReplayMode.LIVE, _call_point())


def test_replay_rejects_mismatched_call_point() -> None:
    service = GoldenCaseReplayService(_Resolver(), ModelInvocationService())
    case = GoldenCase.create(call_point_id="other", name="s")
    with pytest.raises(ValueError, match="does not belong"):
        service.replay(case, ReplayMode.DRY, _call_point())


def test_replay_all_dry() -> None:
    service = GoldenCaseReplayService(_Resolver(), ModelInvocationService())
    cases = [
        GoldenCase.create(call_point_id="intent_classify", name=f"s{i}",
                          baseline_output={"text": str(i)})
        for i in range(3)
    ]
    results = service.replay_all(cases, ReplayMode.DRY, _call_point())
    assert len(results) == 3
    assert all(not r.model_invoked for r in results)
