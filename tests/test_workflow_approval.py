from manju.domain.workflow import (
    ApprovalGateStatus,
    RevisionRequest,
    RevisionScope,
    StageRunStatus,
    WorkflowRunStatus,
    WorkflowStage,
    WorkflowTemplate,
)


def _build_template() -> WorkflowTemplate:
    return WorkflowTemplate.create(
        template_id="standard", version=1, name="标准流", platform="douyin",
        stages=[
            WorkflowStage(
                stage_name="structure", stage_type="EPISODE_LEVEL",
                executor="StructureStageExecutor", agent_type="PlanAgent",
                agent_policy_id="plan_agent_policy",
            ),
            WorkflowStage(
                stage_name="storyboard", stage_type="EPISODE_LEVEL",
                executor="StoryboardStageExecutor", agent_type="StoryboardDirectorAgent",
                agent_policy_id="storyboard_agent_policy",
                depends_on=("structure",), approval_policy="manual",
            ),
        ],
    )


def _run_until_storyboard_awaiting_approval():
    run = _build_template().create_run(project_id="p-1")
    run.start()
    run.stage_run("structure").start({})
    run.stage_run("structure").succeed({})
    run.stage_run("storyboard").start({})
    run.stage_run("storyboard").succeed({"shots": 6}, requires_approval=True)
    return run


def test_open_approval_gate_requires_waiting_stage() -> None:
    run = _build_template().create_run(project_id="p-1")
    run.start()
    try:
        run.open_approval_gate("structure")
    except ValueError as exc:
        assert "waiting approval" in str(exc)
    else:
        raise AssertionError("expected ValueError for non-waiting stage")


def test_open_approval_gate_is_idempotent() -> None:
    run = _run_until_storyboard_awaiting_approval()

    gate1 = run.open_approval_gate("storyboard")
    gate2 = run.open_approval_gate("storyboard")

    assert gate1 is gate2
    assert len(run.approval_gates) == 1
    assert gate1.status == ApprovalGateStatus.PENDING


def test_approval_lets_workflow_continue() -> None:
    run = _run_until_storyboard_awaiting_approval()
    run.open_approval_gate("storyboard")

    stage = run.approve_stage("storyboard", reviewer_id="director-1", comment="ok")

    assert stage.status == StageRunStatus.SUCCEEDED
    assert run.status == WorkflowRunStatus.RUNNING
    assert run.approval_gates[0].status == ApprovalGateStatus.APPROVED
    assert run.approval_gates[0].reviewer_id == "director-1"


def test_rejection_pauses_workflow() -> None:
    run = _run_until_storyboard_awaiting_approval()
    run.open_approval_gate("storyboard")

    stage = run.reject_stage("storyboard", reviewer_id="director-1", comment="重拍")

    assert stage.status == StageRunStatus.FAILED
    assert run.status == WorkflowRunStatus.PAUSED
    assert run.next_runnable_stage() is None
    assert run.approval_gates[0].status == ApprovalGateStatus.REJECTED


def test_revision_resets_stage_to_pending() -> None:
    run = _run_until_storyboard_awaiting_approval()
    run.open_approval_gate("storyboard")
    revision = RevisionRequest(
        revision_instruction="加强第3镜张力",
        target_fields=("image_prompt",),
        rerun_scope=RevisionScope.SHOT,
    )

    stage = run.request_stage_revision(
        "storyboard", reviewer_id="director-1", revision_request=revision, comment="局部修订"
    )

    assert stage.status == StageRunStatus.PENDING
    assert stage.revision_request is revision
    assert run.status == WorkflowRunStatus.RUNNING
    assert run.next_runnable_stage().stage_name == "storyboard"
    gate = run.approval_gates[0]
    assert gate.status == ApprovalGateStatus.REVISION_REQUESTED
    assert gate.revision_request.rerun_scope == RevisionScope.SHOT


def test_revision_request_requires_instruction() -> None:
    try:
        RevisionRequest(revision_instruction="")
    except ValueError as exc:
        assert "revision_instruction" in str(exc)
    else:
        raise AssertionError("expected ValueError for empty instruction")


def test_approve_without_open_gate_raises() -> None:
    run = _run_until_storyboard_awaiting_approval()
    try:
        run.approve_stage("storyboard", reviewer_id="d-1")
    except ValueError as exc:
        assert "pending approval gate" in str(exc)
    else:
        raise AssertionError("expected ValueError when no gate opened")
