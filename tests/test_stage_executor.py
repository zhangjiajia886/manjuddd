from manju.application.stage_executor import (
    IntentStageExecutor,
    StageExecutorRegistry,
    StageResult,
    StoryboardStageExecutor,
)
from manju.domain.workflow import StageRun, StageRunStatus


def build_stage_run(stage_name: str = "intent") -> StageRun:
    return StageRun(
        id="stage-run-1",
        workflow_run_id="workflow-run-1",
        stage_name=stage_name,
        executor="FakeExecutor",
    )


def test_executor_can_register_and_lookup_by_stage_name() -> None:
    registry = StageExecutorRegistry()
    executor = IntentStageExecutor()

    registry.register(executor)

    assert registry.get("intent") is executor


def test_stage_result_can_update_stage_run() -> None:
    stage_run = build_stage_run()
    executor = IntentStageExecutor()

    stage_run.start({"novel": "text"})
    result = executor.execute(stage_run, {"novel": "text"})
    stage_run.succeed(result.output_snapshot, requires_approval=result.requires_approval)

    assert stage_run.status == StageRunStatus.SUCCEEDED
    assert stage_run.input_snapshot == {"novel": "text"}
    assert stage_run.output_snapshot["stage_name"] == "intent"


def test_executor_result_can_require_approval() -> None:
    stage_run = build_stage_run("storyboard")
    executor = StoryboardStageExecutor()

    stage_run.start({"script": "text"})
    result = executor.execute(stage_run, {"script": "text"})
    stage_run.succeed(result.output_snapshot, requires_approval=result.requires_approval)

    assert stage_run.status == StageRunStatus.WAITING_APPROVAL


def test_failed_result_can_write_error_message() -> None:
    stage_run = build_stage_run()
    result = StageResult(output_snapshot={}, error_message="model timeout")

    stage_run.start({})
    if not result.succeeded:
        stage_run.fail(result.error_message)

    assert stage_run.status == StageRunStatus.FAILED
    assert stage_run.error_message == "model timeout"
