"""WorkflowRunFactory 测试：验证创建 WorkflowRun 时固化模型绑定快照。"""
from manju.application.workflow_run_factory import WorkflowRunFactory
from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.values import Modality, OutputType
from manju.domain.workflow import WorkflowStage, WorkflowTemplate


def build_binding(call_point_id: str) -> ModelBinding:
    provider = ModelProvider.create(provider_id="bailian", name="百炼")
    capability = ModelCapability.create(
        model_id="qwen", provider_id="bailian", modality=Modality.TEXT,
        output_types={OutputType.TEXT, OutputType.JSON},
        supports_structured_output=True,
    )
    call_point = ModelCallPoint.create(
        call_point_id=call_point_id, name=call_point_id, modality=Modality.TEXT,
    )
    return ModelBinding.create(call_point, provider, capability, is_default=True)


def build_template() -> WorkflowTemplate:
    return WorkflowTemplate.create(
        template_id="standard_short_drama", version=1, name="标准短剧", platform="douyin",
        stages=[
            WorkflowStage(
                stage_name="intent", stage_type="EPISODE_LEVEL", executor="IntentExec",
                agent_type="PlanAgent", agent_policy_id="plan_v1",
                model_call_point_id="story.intent.analysis",
            ),
            WorkflowStage(
                stage_name="storyboard", stage_type="EPISODE_LEVEL", executor="SbExec",
                agent_type="SbAgent", agent_policy_id="sb_v1", depends_on=("intent",),
                model_call_point_id="storyboard.shot.build",
            ),
            WorkflowStage(
                stage_name="manual_review", stage_type="EPISODE_LEVEL", executor="NoopExec",
                agent_type="ReviewAgent", agent_policy_id="rv_v1", depends_on=("storyboard",),
            ),
        ],
    )


def test_create_run_snapshots_bindings_for_bound_call_points() -> None:
    factory = WorkflowRunFactory()
    factory.register_binding(build_binding("story.intent.analysis"))
    factory.register_binding(build_binding("storyboard.shot.build"))

    run, snapshots = factory.create_run(build_template(), project_id="p-1", episode_id="e-1")

    assert run.project_id == "p-1"
    call_points = {s.call_point_id for s in snapshots}
    assert call_points == {"story.intent.analysis", "storyboard.shot.build"}
    # 每个快照都关联到本次运行
    assert all(s.workflow_run_id == run.id for s in snapshots)
    # 快照固化了模型信息
    assert snapshots[0].binding_snapshot["model_id"] == "qwen"
    # 绑定快照同时固化到对应 StageRun，保证执行期可追溯
    intent_stage = run.stage_run("intent")
    assert intent_stage.model_binding_snapshot is not None
    assert intent_stage.model_binding_snapshot["model_id"] == "qwen"


def test_stage_without_binding_is_skipped() -> None:
    factory = WorkflowRunFactory()
    factory.register_binding(build_binding("story.intent.analysis"))

    _, snapshots = factory.create_run(build_template(), project_id="p-1")

    # storyboard 调用点无默认绑定，manual_review 无调用点 -> 只固化 intent
    assert len(snapshots) == 1
    assert snapshots[0].call_point_id == "story.intent.analysis"
