import pytest

from manju.application.model_governance.binding_evaluator import BindingEvaluator
from manju.application.model_governance.catalog import (
    InMemoryModelCatalogStore,
    ModelCatalog,
    ModelRegistry,
)
from manju.application.model_governance.fake_gateways import (
    FakeImageGateway,
    FakeLLMGateway,
)
from manju.application.model_governance.fake_sources import (
    FakeBailianModelSource,
    FakeVideoModelSource,
    FakeVolcanoModelSource,
)
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.invocation import InvocationStatus
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.selection import ModelSelectionPolicy
from manju.domain.model_governance.values import (
    CallMode,
    HealthState,
    Modality,
    OutputType,
)


# ---------------------------------------------------------------------------
# Provider / Capability
# ---------------------------------------------------------------------------

def test_provider_must_not_store_secrets() -> None:
    with pytest.raises(ValueError, match="secrets"):
        ModelProvider.create(
            provider_id="bailian", name="百炼", provider_policy={"api_key": "x"}
        )


def test_provider_enable_disable_and_health() -> None:
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    assert provider.is_available is True

    provider.disable()
    assert provider.is_enabled is False
    assert provider.can_form_production_binding() is False

    provider.enable()
    provider.report_health(HealthState.UNAVAILABLE, success_rate=0.1)
    assert provider.is_available is False
    assert provider.can_form_production_binding() is False


def test_capability_multi_image_requires_reference_image() -> None:
    with pytest.raises(ValueError, match="multi-image"):
        ModelCapability.create(
            model_id="m", provider_id="p", modality=Modality.IMAGE,
            supports_multi_image=True, supports_reference_image=False,
        )


# ---------------------------------------------------------------------------
# Binding rules (7.6)
# ---------------------------------------------------------------------------

def _llm_capability(provider_id: str = "bailian") -> ModelCapability:
    return ModelCapability.create(
        model_id="qwen", provider_id=provider_id, modality=Modality.TEXT,
        output_types={OutputType.TEXT, OutputType.JSON},
        supports_structured_output=True,
    )


def test_binding_succeeds_for_valid_capability() -> None:
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    call_point = ModelCallPoint.create(
        call_point_id="script_generation", name="剧本生成", modality=Modality.TEXT,
        requires_structured_output=True,
    )

    binding = ModelBinding.create(call_point, provider, _llm_capability(), is_default=True)

    assert binding.call_point_id == "script_generation"
    assert binding.model_id == "qwen"
    assert binding.snapshot()["is_default"] is True


def test_disabled_provider_cannot_be_bound() -> None:
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    provider.disable()
    call_point = ModelCallPoint.create(
        call_point_id="cp", name="cp", modality=Modality.TEXT
    )

    with pytest.raises(ValueError, match="disabled"):
        ModelBinding.create(call_point, provider, _llm_capability())


def test_unavailable_provider_cannot_be_default() -> None:
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    provider.report_health(HealthState.UNAVAILABLE)
    call_point = ModelCallPoint.create(
        call_point_id="cp", name="cp", modality=Modality.TEXT
    )

    with pytest.raises(ValueError, match="unavailable"):
        ModelBinding.create(call_point, provider, _llm_capability())


def test_modality_must_be_supported() -> None:
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    call_point = ModelCallPoint.create(
        call_point_id="cp", name="cp", modality=Modality.IMAGE
    )

    with pytest.raises(ValueError, match="modality"):
        ModelBinding.create(call_point, provider, _llm_capability())


def test_reference_image_call_point_requires_capability() -> None:
    provider = ModelProvider.create(provider_id="volcano", name="火山")
    capability = ModelCapability.create(
        model_id="doubao", provider_id="volcano", modality=Modality.IMAGE,
        supports_reference_image=False,
    )
    call_point = ModelCallPoint.create(
        call_point_id="shot_image", name="分镜出图", modality=Modality.IMAGE,
        requires_reference_image=True,
    )

    with pytest.raises(ValueError, match="reference image"):
        ModelBinding.create(call_point, provider, capability)


def test_async_media_requires_async_polling() -> None:
    provider = ModelProvider.create(provider_id="kling", name="可灵")
    capability = ModelCapability.create(
        model_id="kling-video", provider_id="kling", modality=Modality.VIDEO,
        supported_call_modes={CallMode.SYNC},
    )
    call_point = ModelCallPoint.create(
        call_point_id="video_gen", name="视频生成", modality=Modality.VIDEO,
        is_async_media=True,
    )

    with pytest.raises(ValueError, match="async_polling"):
        ModelBinding.create(call_point, provider, capability)


# ---------------------------------------------------------------------------
# Invocation service (7.5)
# ---------------------------------------------------------------------------

def _valid_llm_binding() -> tuple[ModelCallPoint, ModelBinding]:
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    call_point = ModelCallPoint.create(
        call_point_id="script_generation", name="剧本生成", modality=Modality.TEXT,
        requires_structured_output=True,
    )
    binding = ModelBinding.create(call_point, provider, _llm_capability())
    return call_point, binding


def test_fake_call_records_invocation() -> None:
    service = ModelInvocationService()
    call_point, binding = _valid_llm_binding()

    invocation = service.call(
        FakeLLMGateway(), call_point, binding, {"prompt": "hi"}, stage_run_id="sr-1"
    )

    assert invocation.status == InvocationStatus.SUCCEEDED
    assert invocation.stage_run_id == "sr-1"
    assert invocation.latency_ms is not None
    assert len(service.invocations) == 1


def test_failed_call_records_failed_status() -> None:
    service = ModelInvocationService()
    call_point, binding = _valid_llm_binding()

    invocation = service.call(
        FakeLLMGateway(fail=True), call_point, binding, {"prompt": "hi"}
    )

    assert invocation.status == InvocationStatus.FAILED
    assert invocation.error_message == "fake llm failure"


def test_binding_must_match_call_point() -> None:
    service = ModelInvocationService()
    call_point, binding = _valid_llm_binding()
    other = ModelCallPoint.create(
        call_point_id="other", name="other", modality=Modality.TEXT
    )

    with pytest.raises(ValueError, match="does not belong"):
        service.call(FakeLLMGateway(), other, binding, {})


def test_image_gateway_records_invocation() -> None:
    service = ModelInvocationService()
    provider = ModelProvider.create(provider_id="volcano", name="火山")
    capability = ModelCapability.create(
        model_id="doubao", provider_id="volcano", modality=Modality.IMAGE,
        supports_reference_image=True,
    )
    call_point = ModelCallPoint.create(
        call_point_id="shot_image", name="分镜出图", modality=Modality.IMAGE,
        requires_reference_image=True,
    )
    binding = ModelBinding.create(call_point, provider, capability)

    invocation = service.call(FakeImageGateway(), call_point, binding, {"prompt": "a"})

    assert invocation.status == InvocationStatus.SUCCEEDED
    assert "image_uri" in invocation.output_snapshot


# ---------------------------------------------------------------------------
# Catalog / Registry (7.3)
# ---------------------------------------------------------------------------

def _populated_catalog() -> ModelCatalog:
    store = InMemoryModelCatalogStore()
    registry = ModelRegistry(store)
    registry.sync_all([
        FakeBailianModelSource(count=25),
        FakeVolcanoModelSource(count=10),
        FakeVideoModelSource(count=5),
    ])
    return ModelCatalog(store)


def test_catalog_paginates_large_model_list() -> None:
    catalog = _populated_catalog()

    page1 = catalog.query(page=1, page_size=20)
    assert len(page1.items) == 20
    assert page1.total == 40
    assert page1.total_pages == 2

    page2 = catalog.query(page=2, page_size=20)
    assert len(page2.items) == 20


def test_catalog_filters_by_provider_modality_and_flags() -> None:
    catalog = _populated_catalog()

    by_provider = catalog.query(provider_id="bailian", page_size=100)
    assert by_provider.total == 25
    assert all(e.provider_id == "bailian" for e in by_provider.items)

    by_modality = catalog.query(modality=Modality.VIDEO, page_size=100)
    assert by_modality.total == 5

    by_flag = catalog.query(capability_flags={"reference_image"}, page_size=100)
    assert by_flag.total == 10
    assert all("reference_image" in e.capability_flags for e in by_flag.items)


def test_registry_rejects_mismatched_provider_entries() -> None:
    class BadSource:
        provider_id = "bailian"

        def fetch(self):
            from manju.application.model_governance.catalog import ModelCatalogEntry
            yield ModelCatalogEntry(
                model_id="x", provider_id="volcano", modality=Modality.TEXT,
                display_name="x",
            )

    registry = ModelRegistry(InMemoryModelCatalogStore())
    with pytest.raises(ValueError, match="yielded entry"):
        registry.sync(BadSource())


def test_invalid_page_args_raise() -> None:
    catalog = _populated_catalog()
    with pytest.raises(ValueError):
        catalog.query(page=0)
    with pytest.raises(ValueError):
        catalog.query(page_size=0)


# ---------------------------------------------------------------------------
# Binding evaluation against selection policy (7.6)
# ---------------------------------------------------------------------------

def test_binding_evaluation_respects_budgets() -> None:
    call_point = ModelCallPoint.create(
        call_point_id="cp", name="cp", modality=Modality.TEXT,
        selection_policy=ModelSelectionPolicy(
            cost_budget=0.01, latency_budget_ms=50, min_success_rate=0.8,
        ),
    )
    service = ModelInvocationService()
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    binding = ModelBinding.create(call_point, provider, _llm_capability("bailian"))
    for _ in range(5):
        service.call(FakeLLMGateway(latency_ms=10, cost=0.001), call_point, binding, {})

    evaluation = BindingEvaluator().evaluate(call_point, service.invocations)

    assert evaluation.eligible is True
    assert evaluation.success_rate == 1.0


def test_binding_evaluation_flags_budget_violation() -> None:
    call_point = ModelCallPoint.create(
        call_point_id="cp", name="cp", modality=Modality.TEXT,
        selection_policy=ModelSelectionPolicy(cost_budget=0.0005, latency_budget_ms=5),
    )
    service = ModelInvocationService()
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    binding = ModelBinding.create(call_point, provider, _llm_capability("bailian"))
    service.call(FakeLLMGateway(latency_ms=100, cost=0.05), call_point, binding, {})

    evaluation = BindingEvaluator().evaluate(call_point, service.invocations)

    assert evaluation.eligible is False
    assert any("cost" in v for v in evaluation.violations)
    assert any("latency" in v for v in evaluation.violations)
