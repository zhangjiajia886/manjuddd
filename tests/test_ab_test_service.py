"""PromptTemplate A/B 测试服务测试（§17.7）。"""
import pytest

from manju.application.model_governance.ab_test_service import PromptTemplateABTestService
from manju.application.model_governance.fake_gateways import FakeLLMGateway
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.application.model_governance.trial_service import ResolvedModel
from manju.domain.model_governance.callpoint import ModelCallPoint
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.values import Modality, OutputType
from manju.domain.prompt_template import PromptTemplate


class _Resolver:
    def __init__(self, gateway) -> None:
        self._gateway = gateway

    def resolve(self, model_id):
        provider = ModelProvider.create(provider_id="bailian", name="bailian")
        capability = ModelCapability.create(
            model_id=model_id, provider_id="bailian", modality=Modality.TEXT,
            output_types={OutputType.TEXT},
        )
        return ResolvedModel(provider=provider, capability=capability, gateway=self._gateway)


def _call_point() -> ModelCallPoint:
    return ModelCallPoint.create(
        call_point_id="intent_classify", name="意图分析", modality=Modality.TEXT,
    )


def _variants() -> tuple[PromptTemplate, PromptTemplate]:
    a = PromptTemplate.create(template_id="intent", version=1, body="简洁判断：{{text}}")
    b = PromptTemplate.create(
        template_id="intent", version=2, body="请详细逐步分析并判断题材：{{text}}"
    )
    return a, b


def test_ab_test_runs_both_variants_and_records_invocations() -> None:
    inv = ModelInvocationService()
    service = PromptTemplateABTestService(_Resolver(FakeLLMGateway()), inv)
    a, b = _variants()
    inputs = [{"text": "龙傲天穿越末世"}, {"text": "校园恋爱"}]

    report = service.run(_call_point(), "qwen-max", a, b, inputs)
    assert report.variant_a.total == 2
    assert report.variant_b.total == 2
    # 每个变体各 2 次调用，共 4 条 ModelInvocation
    assert len(inv.invocations) == 4


def test_ab_test_winner_by_success_rate() -> None:
    # 当渲染后的提示词包含“详细”（变体 B）时让网关失败，从而 A 成功率更高
    def responder(req):
        prompt = str(req.payload.get("prompt", ""))
        if "详细" in prompt:
            raise RuntimeError("variant B unstable")
        return {"text": "ok"}

    inv = ModelInvocationService()
    service = PromptTemplateABTestService(_Resolver(FakeLLMGateway(responder=responder)), inv)
    a, b = _variants()
    inputs = [{"text": "t1"}, {"text": "t2"}]

    report = service.run(_call_point(), "qwen-max", a, b, inputs)
    assert report.variant_a.success_rate == 1.0
    assert report.variant_b.success_rate == 0.0
    assert report.winner_template_id == "intent"
    assert report.winner_version == 1  # 变体 A 胜出


def test_ab_test_tie_returns_no_winner() -> None:
    inv = ModelInvocationService()
    service = PromptTemplateABTestService(_Resolver(FakeLLMGateway()), inv)
    a, b = _variants()
    report = service.run(_call_point(), "qwen-max", a, b, [{"text": "x"}])
    # 同网关同延迟，成功率与耗时均相同 → 平局
    assert report.winner_template_id is None
    assert report.winner_version is None


def test_ab_test_empty_inputs_rejected() -> None:
    service = PromptTemplateABTestService(_Resolver(FakeLLMGateway()), ModelInvocationService())
    a, b = _variants()
    with pytest.raises(ValueError, match="inputs"):
        service.run(_call_point(), "qwen-max", a, b, [])
