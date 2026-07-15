from manju.application.model_backed_stage_executor import ModelBackedStageExecutor
from manju.application.model_governance.fake_gateways import FakeLLMGateway
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.application.stage_executor import StageExecutorRegistry
from manju.application.workflow_engine import WorkflowEngine
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.invocation import InvocationStatus
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.values import Modality, OutputType
from manju.domain.workflow import (
    StageRun,
    StageRunStatus,
    WorkflowRunStatus,
    WorkflowStage,
    WorkflowTemplate,
)


def _llm_call_point_and_binding(call_point_id: str) -> tuple[ModelCallPoint, ModelBinding]:
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    call_point = ModelCallPoint.create(
        call_point_id=call_point_id, name=call_point_id, modality=Modality.TEXT,
    )
    capability = ModelCapability.create(
        model_id="qwen", provider_id="bailian", modality=Modality.TEXT,
        output_types={OutputType.TEXT, OutputType.JSON},
    )
    binding = ModelBinding.create(call_point, provider, capability)
    return call_point, binding


def _stage_run(stage_name: str = "intent") -> StageRun:
    return StageRun(
        id="sr-1", workflow_run_id="wf-1", stage_name=stage_name, executor="ModelBacked"
    )


def test_stage_execution_records_invocation() -> None:
    service = ModelInvocationService()
    call_point, binding = _llm_call_point_and_binding("intent")
    executor = ModelBackedStageExecutor(
        stage_name="intent",
        gateway=FakeLLMGateway(),
        call_point=call_point,
        binding=binding,
        invocation_service=service,
    )
    stage_run = _stage_run()

    result = executor.execute(stage_run, {"novel": "text"})

    assert result.succeeded is True
    assert len(service.invocations) == 1
    invocation = service.invocations[0]
    assert invocation.status == InvocationStatus.SUCCEEDED
    assert invocation.stage_run_id == stage_run.id
    assert result.output_snapshot["invocation_id"] == invocation.id


def test_failed_model_call_fails_stage_and_records_invocation() -> None:
    service = ModelInvocationService()
    call_point, binding = _llm_call_point_and_binding("intent")
    executor = ModelBackedStageExecutor(
        stage_name="intent",
        gateway=FakeLLMGateway(fail=True),
        call_point=call_point,
        binding=binding,
        invocation_service=service,
    )

    result = executor.execute(_stage_run(), {"novel": "text"})

    assert result.succeeded is False
    assert result.error_message == "fake llm failure"
    assert len(service.invocations) == 1
    assert service.invocations[0].status == InvocationStatus.FAILED


def _template() -> WorkflowTemplate:
    return WorkflowTemplate.create(
        template_id="t", version=1, name="n", platform="douyin",
        stages=[
            WorkflowStage(
                stage_name="intent", stage_type="EPISODE_LEVEL",
                executor="ModelBacked", agent_type="PlanAgent",
                agent_policy_id="plan_agent_policy",
            ),
            WorkflowStage(
                stage_name="structure", stage_type="EPISODE_LEVEL",
                executor="ModelBacked", agent_type="PlanAgent",
                agent_policy_id="plan_agent_policy", depends_on=("intent",),
            ),
            WorkflowStage(
                stage_name="episode_script", stage_type="EPISODE_LEVEL",
                executor="ModelBacked", agent_type="PlanAgent",
                agent_policy_id="plan_agent_policy", depends_on=("structure",),
            ),
        ],
    )


def test_engine_run_records_one_invocation_per_stage() -> None:
    service = ModelInvocationService()
    registry = StageExecutorRegistry()
    for name in ("intent", "structure", "episode_script"):
        call_point, binding = _llm_call_point_and_binding(name)
        registry.register(
            ModelBackedStageExecutor(
                stage_name=name,
                gateway=FakeLLMGateway(),
                call_point=call_point,
                binding=binding,
                invocation_service=service,
            )
        )
    engine = WorkflowEngine(registry)
    run = _template().create_run(project_id="project-1", episode_id="episode-1")

    result = engine.run_until_blocked(run)

    assert result.workflow_status == WorkflowRunStatus.COMPLETED
    # 三个阶段，三条调用记录
    assert len(service.invocations) == 3
    assert {inv.call_point_id for inv in service.invocations} == {
        "intent", "structure", "episode_script",
    }
    # 每条调用都关联到对应的 StageRun
    stage_run_ids = {sr.id for sr in run.stage_runs}
    assert all(inv.stage_run_id in stage_run_ids for inv in service.invocations)
    assert run.stage_run("episode_script").status == StageRunStatus.SUCCEEDED
