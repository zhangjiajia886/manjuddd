"""Text Planning 链路集成测试：验证执行器产出领域对象并记录 ModelInvocation。"""
from manju.application.model_governance.fake_gateways import FakeLLMGateway
from manju.application.model_governance.invocation_service import ModelInvocationService
from manju.application.text_planning import (
    EpisodeScriptPlanningExecutor,
    IntentPlanningExecutor,
    PlanningContext,
    StoryboardPlanningExecutor,
    StructurePlanningExecutor,
)
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.values import Modality, OutputType
from manju.domain.workflow import StageRun


def build_context(fail: bool = False) -> tuple[PlanningContext, ModelInvocationService]:
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    capability = ModelCapability.create(
        model_id="qwen", provider_id="bailian", modality=Modality.TEXT,
        output_types={OutputType.TEXT, OutputType.JSON},
        supports_structured_output=True,
    )
    call_point = ModelCallPoint.create(
        call_point_id="story.episode_script.write", name="剧本生成",
        modality=Modality.TEXT, requires_structured_output=True,
    )
    binding = ModelBinding.create(call_point, provider, capability, is_default=True)
    service = ModelInvocationService()
    context = PlanningContext(
        gateway=FakeLLMGateway(fail=fail),
        call_point=call_point,
        binding=binding,
        invocation_service=service,
    )
    return context, service


def _stage_run(stage_name: str) -> StageRun:
    return StageRun(
        id=f"stage-{stage_name}", workflow_run_id="wf-1",
        stage_name=stage_name, executor="exec",
    )


def test_text_planning_chain_produces_storyboard_with_invocations() -> None:
    context, service = build_context()

    intent_exec = IntentPlanningExecutor(context)
    intent_exec.execute(_stage_run("intent"), {"genre": "玄幻", "platform": "douyin"})

    structure_exec = StructurePlanningExecutor(context)
    structure_exec.execute(_stage_run("structure"), {})

    script_exec = EpisodeScriptPlanningExecutor(
        context, intent_exec.last_intent, structure_exec.last_structure,
    )
    script_exec.execute(_stage_run("episode_script"), {"episode_id": "ep-1"})

    storyboard_exec = StoryboardPlanningExecutor(context, script_exec.last_script)
    result = storyboard_exec.execute(_stage_run("storyboard"), {"location": "雨夜巷口"})

    assert intent_exec.last_intent.genre == "玄幻"
    assert len(structure_exec.last_structure.beats) == 3
    assert len(script_exec.last_script.beats) == 3
    assert storyboard_exec.last_storyboard is not None
    assert result.requires_approval is True
    assert result.output_snapshot["shot_count"] == 3
    # 每个阶段都记录一次 ModelInvocation
    assert len(service.invocations) == 4
    assert all(inv.status.value == "succeeded" for inv in service.invocations)


def test_failed_model_call_records_failed_invocation() -> None:
    context, service = build_context(fail=True)

    intent_exec = IntentPlanningExecutor(context)
    result = intent_exec.execute(_stage_run("intent"), {"genre": "玄幻"})

    assert result.succeeded is False
    assert intent_exec.last_intent is None
    assert len(service.invocations) == 1
    assert service.invocations[0].status.value == "failed"
