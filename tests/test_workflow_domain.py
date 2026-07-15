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
                stage_name="storyboard",
                stage_type="EPISODE_LEVEL",
                executor="StoryboardStageExecutor",
                agent_type="StoryboardDirectorAgent",
                agent_policy_id="storyboard_agent_policy",
                depends_on=("structure",),
                approval_policy="manual",
            ),
        ],
    )


def test_can_create_workflow_run_from_template() -> None:
    workflow_run = build_template().create_run(project_id="project-1", episode_id="episode-1")

    assert workflow_run.template_id == "standard_short_drama"
    assert workflow_run.template_snapshot["version"] == 1
    assert [stage.stage_name for stage in workflow_run.stage_runs] == [
        "intent",
        "structure",
        "storyboard",
    ]


def test_stage_runs_follow_dependency_order() -> None:
    workflow_run = build_template().create_run(project_id="project-1")
    workflow_run.start()

    assert workflow_run.next_runnable_stage().stage_name == "intent"
    workflow_run.stage_run("intent").start({"input": "intent"})
    workflow_run.stage_run("intent").succeed({"output": "intent"})

    assert workflow_run.next_runnable_stage().stage_name == "structure"


def test_stage_cannot_run_when_dependency_is_not_completed() -> None:
    workflow_run = build_template().create_run(project_id="project-1")
    workflow_run.start()

    storyboard = workflow_run.stage_run("storyboard")

    assert workflow_run.dependencies_satisfied(storyboard) is False
    assert workflow_run.next_runnable_stage().stage_name == "intent"


def test_waiting_approval_cannot_auto_advance() -> None:
    workflow_run = build_template().create_run(project_id="project-1")
    workflow_run.start()
    workflow_run.stage_run("intent").start({})
    workflow_run.stage_run("intent").succeed({})
    workflow_run.stage_run("structure").start({})
    workflow_run.stage_run("structure").succeed({})
    workflow_run.stage_run("storyboard").start({})
    workflow_run.stage_run("storyboard").succeed({}, requires_approval=True)

    assert workflow_run.stage_run("storyboard").status == StageRunStatus.WAITING_APPROVAL
    assert workflow_run.next_runnable_stage() is None


def test_failed_stage_can_be_rerun() -> None:
    workflow_run = build_template().create_run(project_id="project-1")
    workflow_run.start()

    workflow_run.fail_stage("intent", "model timeout")
    rerun = workflow_run.rerun_stage("intent")

    assert rerun.status == StageRunStatus.PENDING
    assert workflow_run.status == WorkflowRunStatus.RUNNING


def test_workflow_run_can_pause_and_resume() -> None:
    workflow_run = build_template().create_run(project_id="project-1")
    workflow_run.start()

    workflow_run.pause()
    assert workflow_run.status == WorkflowRunStatus.PAUSED
    assert workflow_run.next_runnable_stage() is None

    workflow_run.resume()
    assert workflow_run.status == WorkflowRunStatus.RUNNING
