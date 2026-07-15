from manju.application.stage_executor import (
    FakeStageExecutor,
    StageExecutorRegistry,
    StageResult,
)
from manju.application.workflow_engine import WorkflowEngine
from manju.domain.workflow import (
    StageRunStatus,
    WorkflowRunStatus,
    WorkflowStage,
    WorkflowTemplate,
)


def build_template() -> WorkflowTemplate:
    return WorkflowTemplate.create(
        template_id="standard_short_drama",
        version=1,
        name="标准短剧生产流",
        platform="douyin",
        stages=[
            WorkflowStage(
                stage_name="intent",
                stage_type="EPISODE_LEVEL",
                executor="IntentStageExecutor",
                agent_type="PlanAgent",
                agent_policy_id="plan_agent_policy",
            ),
            WorkflowStage(
                stage_name="structure",
                stage_type="EPISODE_LEVEL",
                executor="StructureStageExecutor",
                agent_type="PlanAgent",
                agent_policy_id="plan_agent_policy",
                depends_on=("intent",),
            ),
            WorkflowStage(
                stage_name="episode_script",
                stage_type="EPISODE_LEVEL",
                executor="EpisodeScriptStageExecutor",
                agent_type="PlanAgent",
                agent_policy_id="plan_agent_policy",
                depends_on=("structure",),
            ),
            WorkflowStage(
                stage_name="storyboard",
                stage_type="EPISODE_LEVEL",
                executor="StoryboardStageExecutor",
                agent_type="StoryboardDirectorAgent",
                agent_policy_id="storyboard_agent_policy",
                depends_on=("episode_script",),
                approval_policy="manual",
            ),
        ],
    )


def build_registry(*, fail_stage: str | None = None) -> StageExecutorRegistry:
    registry = StageExecutorRegistry()
    for name in ("intent", "structure", "episode_script"):
        if name == fail_stage:
            registry.register(_FailingExecutor(name))
        else:
            registry.register(FakeStageExecutor(stage_name=name))
    # storyboard 需要审批
    if fail_stage == "storyboard":
        registry.register(_FailingExecutor("storyboard"))
    else:
        registry.register(FakeStageExecutor(stage_name="storyboard", requires_approval=True))
    return registry


class _FailingExecutor:
    def __init__(self, stage_name: str) -> None:
        self.stage_name = stage_name

    def execute(self, stage_run, input_snapshot) -> StageResult:  # noqa: ANN001
        return StageResult(output_snapshot={}, error_message="boom")


def test_run_drives_until_storyboard_waits_for_approval() -> None:
    run = build_template().create_run(project_id="project-1", episode_id="episode-1")
    engine = WorkflowEngine(build_registry())

    result = engine.run_until_blocked(run)

    assert result.waiting_approval is True
    assert run.status == WorkflowRunStatus.WAITING_APPROVAL
    # 前三个阶段成功，storyboard 等待审批
    assert run.stage_run("episode_script").status == StageRunStatus.SUCCEEDED
    assert run.stage_run("storyboard").status == StageRunStatus.WAITING_APPROVAL
    # 自动开启了一个审批门
    assert len(run.approval_gates) == 1
    assert [r.stage_name for r in result.executed] == [
        "intent", "structure", "episode_script", "storyboard",
    ]


def test_upstream_outputs_flow_into_downstream_input() -> None:
    run = build_template().create_run(project_id="project-1")
    engine = WorkflowEngine(build_registry())

    engine.run_until_blocked(run)

    structure_input = run.stage_run("structure").input_snapshot
    assert "intent" in structure_input["upstream_outputs"]


def test_approval_then_resume_completes_workflow() -> None:
    run = build_template().create_run(project_id="project-1")
    engine = WorkflowEngine(build_registry())
    engine.run_until_blocked(run)
    assert run.status == WorkflowRunStatus.WAITING_APPROVAL

    # 人工审批通过：把工作流恢复运行并再驱动
    run.approve_stage("storyboard", reviewer_id="director-1")
    run.status = WorkflowRunStatus.RUNNING
    result = engine.run_until_blocked(run)

    assert result.workflow_status == WorkflowRunStatus.COMPLETED
    assert run.status == WorkflowRunStatus.COMPLETED


def test_rejection_pauses_workflow() -> None:
    run = build_template().create_run(project_id="project-1")
    engine = WorkflowEngine(build_registry())
    engine.run_until_blocked(run)

    run.reject_stage("storyboard", reviewer_id="director-1", comment="重来")

    assert run.status == WorkflowRunStatus.PAUSED
    assert run.stage_run("storyboard").status == StageRunStatus.FAILED
    # 暂停后引擎不再推进
    result = engine.run_until_blocked(run)
    assert result.executed == ()
    assert run.status == WorkflowRunStatus.PAUSED


def test_stage_failure_fails_workflow_and_stops() -> None:
    run = build_template().create_run(project_id="project-1")
    engine = WorkflowEngine(build_registry(fail_stage="structure"))

    result = engine.run_until_blocked(run)

    assert result.workflow_status == WorkflowRunStatus.FAILED
    assert run.stage_run("structure").status == StageRunStatus.FAILED
    # episode_script 不应被执行
    assert run.stage_run("episode_script").status == StageRunStatus.PENDING


def test_revision_request_reruns_storyboard() -> None:
    from manju.domain.workflow import RevisionRequest, RevisionScope

    run = build_template().create_run(project_id="project-1")
    engine = WorkflowEngine(build_registry())
    engine.run_until_blocked(run)

    run.request_stage_revision(
        "storyboard",
        reviewer_id="director-1",
        revision_request=RevisionRequest(
            revision_instruction="第 3 镜重画", rerun_scope=RevisionScope.STAGE
        ),
    )
    # 打回后 storyboard 回到 PENDING，工作流 RUNNING，可再次驱动到等待审批
    assert run.stage_run("storyboard").status == StageRunStatus.PENDING
    result = engine.run_until_blocked(run)

    assert result.waiting_approval is True
    assert run.stage_run("storyboard").revision_request is not None
