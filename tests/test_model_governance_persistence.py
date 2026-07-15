from manju.domain.model_governance.callpoint import (
    ModelBinding,
    ModelCallPoint,
    WorkflowModelBinding,
)
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.invocation import ModelInvocation
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.selection import ModelSelectionPolicy
from manju.domain.model_governance.values import (
    CallMode,
    HealthState,
    Modality,
    OutputType,
)
from manju.infrastructure.database import Base, build_engine, build_session_factory
from manju.infrastructure.sqlalchemy_uow import SQLAlchemyUnitOfWork


def build_uow() -> SQLAlchemyUnitOfWork:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    return SQLAlchemyUnitOfWork(build_session_factory(engine))


def test_persist_provider_with_health() -> None:
    uow = build_uow()
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    provider.report_health(HealthState.DEGRADED, success_rate=0.9, avg_latency_ms=30.0)

    with uow:
        uow.model_providers.add(provider)
        uow.commit()

    with uow:
        loaded = uow.model_providers.get("bailian")

    assert loaded is not None
    assert loaded.name == "百炼"
    assert loaded.health.state == HealthState.DEGRADED
    assert loaded.health.success_rate == 0.9


def test_persist_capability_and_lookup_by_model() -> None:
    uow = build_uow()
    capability = ModelCapability.create(
        model_id="qwen", provider_id="bailian", modality=Modality.TEXT,
        supported_call_modes={CallMode.SYNC, CallMode.STREAMING},
        output_types={OutputType.TEXT, OutputType.JSON},
        supports_structured_output=True, max_input_tokens=8000,
    )

    with uow:
        uow.model_capabilities.add(capability)
        uow.commit()

    with uow:
        loaded = uow.model_capabilities.get_for_model("bailian", "qwen")

    assert loaded is not None
    assert loaded.supports_structured_output is True
    assert CallMode.STREAMING in loaded.supported_call_modes
    assert loaded.max_input_tokens == 8000


def test_persist_call_point_and_binding() -> None:
    uow = build_uow()
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    capability = ModelCapability.create(
        model_id="qwen", provider_id="bailian", modality=Modality.TEXT,
        supports_structured_output=True,
    )
    call_point = ModelCallPoint.create(
        call_point_id="script_generation", name="剧本生成", modality=Modality.TEXT,
        requires_structured_output=True,
        selection_policy=ModelSelectionPolicy(cost_budget=0.02, latency_budget_ms=200),
    )
    binding = ModelBinding.create(call_point, provider, capability, is_default=True)

    with uow:
        uow.model_call_points.add(call_point)
        uow.model_bindings.add(binding)
        uow.commit()

    with uow:
        loaded_cp = uow.model_call_points.get("script_generation")
        loaded_binding = uow.model_bindings.get(binding.id)

    assert loaded_cp is not None
    assert loaded_cp.selection_policy.cost_budget == 0.02
    assert loaded_binding is not None
    assert loaded_binding.is_default is True
    assert loaded_binding.model_id == "qwen"


def test_persist_workflow_binding_snapshot() -> None:
    uow = build_uow()
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    capability = ModelCapability.create(
        model_id="qwen", provider_id="bailian", modality=Modality.TEXT,
    )
    call_point = ModelCallPoint.create(
        call_point_id="cp", name="cp", modality=Modality.TEXT
    )
    binding = ModelBinding.create(call_point, provider, capability)
    wf_binding = WorkflowModelBinding.from_binding("wr-1", binding)

    with uow:
        uow.model_bindings.add_workflow_binding(wf_binding)
        uow.commit()

    with uow:
        bindings = uow.model_bindings.list_workflow_bindings("wr-1")

    assert len(bindings) == 1
    assert bindings[0].binding_snapshot["model_id"] == "qwen"


def test_find_default_binding_for_call_point() -> None:
    uow = build_uow()
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    capability = ModelCapability.create(
        model_id="qwen", provider_id="bailian", modality=Modality.TEXT,
    )
    call_point = ModelCallPoint.create(
        call_point_id="script_generation", name="剧本生成", modality=Modality.TEXT,
    )
    default_binding = ModelBinding.create(call_point, provider, capability, is_default=True)
    other_binding = ModelBinding.create(call_point, provider, capability, is_default=False)

    with uow:
        uow.model_bindings.add(default_binding)
        uow.model_bindings.add(other_binding)
        uow.commit()

    with uow:
        found = uow.model_bindings.find_default_for_call_point("script_generation")
        missing = uow.model_bindings.find_default_for_call_point("unknown")

    assert found is not None
    assert found.is_default is True
    assert found.id == default_binding.id
    assert missing is None


def test_persist_model_invocation() -> None:
    uow = build_uow()
    invocation = ModelInvocation.start(
        call_point_id="cp", provider_id="bailian", model_id="qwen",
        input_snapshot={"prompt": "hi"}, stage_run_id="sr-1",
    )
    invocation.succeed(output_snapshot={"text": "ok"}, latency_ms=12.0, cost=0.001)

    with uow:
        uow.governance_model_invocations.add(invocation)
        uow.commit()

    with uow:
        loaded = uow.governance_model_invocations.get(invocation.id)
        for_cp = uow.governance_model_invocations.list_for_call_point("cp")

    assert loaded is not None
    assert loaded.status.value == "succeeded"
    assert loaded.output_snapshot == {"text": "ok"}
    assert loaded.stage_run_id == "sr-1"
    assert len(for_cp) == 1
