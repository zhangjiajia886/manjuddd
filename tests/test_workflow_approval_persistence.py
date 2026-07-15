from manju.domain.workflow import (
    ApprovalGateStatus,
    RevisionRequest,
    RevisionScope,
    StageRunStatus,
    WorkflowStage,
    WorkflowTemplate,
)
from manju.infrastructure.database import Base, build_engine, build_session_factory
from manju.infrastructure.sqlalchemy_uow import SQLAlchemyUnitOfWork


def build_uow() -> SQLAlchemyUnitOfWork:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    return SQLAlchemyUnitOfWork(build_session_factory(engine))


def _build_run():
    template = WorkflowTemplate.create(
        template_id="standard", version=1, name="标准流", platform="douyin",
        stages=[
            WorkflowStage(
                stage_name="storyboard", stage_type="EPISODE_LEVEL",
                executor="StoryboardStageExecutor", agent_type="StoryboardDirectorAgent",
                agent_policy_id="storyboard_agent_policy", approval_policy="manual",
            ),
        ],
    )
    run = template.create_run(project_id="p-1")
    run.start()
    run.stage_run("storyboard").start({})
    run.stage_run("storyboard").succeed({"shots": 6}, requires_approval=True)
    return run


def test_persist_workflow_run_with_revision_gate() -> None:
    uow = build_uow()
    run = _build_run()
    run.open_approval_gate("storyboard")
    run.request_stage_revision(
        "storyboard",
        reviewer_id="director-1",
        revision_request=RevisionRequest(
            revision_instruction="加强第3镜张力",
            target_fields=("image_prompt",),
            rerun_scope=RevisionScope.SHOT,
        ),
        comment="局部修订",
    )

    with uow:
        uow.workflow_runs.add(run)
        uow.commit()

    with uow:
        loaded = uow.workflow_runs.get(run.id)

    assert loaded is not None
    stage = loaded.stage_run("storyboard")
    assert stage.status == StageRunStatus.PENDING
    assert stage.revision_request is not None
    assert stage.revision_request.rerun_scope == RevisionScope.SHOT
    assert stage.revision_request.target_fields == ("image_prompt",)

    assert len(loaded.approval_gates) == 1
    gate = loaded.approval_gates[0]
    assert gate.status == ApprovalGateStatus.REVISION_REQUESTED
    assert gate.reviewer_id == "director-1"
    assert gate.revision_request.revision_instruction == "加强第3镜张力"


def _build_two_stage_run():
    template = WorkflowTemplate.create(
        template_id="standard", version=1, name="标准流", platform="douyin",
        stages=[
            WorkflowStage(
                stage_name="intent", stage_type="EPISODE_LEVEL",
                executor="IntentStageExecutor", agent_type="IntentAgent",
                agent_policy_id="intent_policy", approval_policy="auto",
            ),
            WorkflowStage(
                stage_name="storyboard", stage_type="EPISODE_LEVEL",
                executor="StoryboardStageExecutor", agent_type="StoryboardDirectorAgent",
                agent_policy_id="storyboard_policy", approval_policy="manual",
                depends_on=("intent",),
            ),
        ],
    )
    run = template.create_run(project_id="p-1", episode_id="ep-1")
    run.start()
    return run


def test_persist_multi_stage_with_dependencies_and_snapshots() -> None:
    """多 stage + depends_on + 各类 snapshot 字段往返。"""
    uow = build_uow()
    run = _build_two_stage_run()
    intent = run.stage_run("intent")
    intent.start({"brief": "末世题材"})
    intent.bind_snapshots(
        agent_policy_snapshot={"temperature": 0.7},
        prompt_template_snapshot={"id": "tpl-1", "body": "写大纲"},
        model_binding_snapshot={"provider": "openai", "model": "gpt-4o"},
    )
    intent.succeed({"outline": "三幕结构"})

    with uow:
        uow.workflow_runs.add(run)
        uow.commit()
    with uow:
        loaded = uow.workflow_runs.get(run.id)

    assert loaded is not None
    assert loaded.episode_id == "ep-1"
    assert len(loaded.stage_runs) == 2
    got_intent = loaded.stage_run("intent")
    assert got_intent.status == StageRunStatus.SUCCEEDED
    assert got_intent.input_snapshot == {"brief": "末世题材"}
    assert got_intent.output_snapshot == {"outline": "三幕结构"}
    assert got_intent.agent_policy_snapshot == {"temperature": 0.7}
    assert got_intent.prompt_template_snapshot == {"id": "tpl-1", "body": "写大纲"}
    assert got_intent.model_binding_snapshot == {"provider": "openai", "model": "gpt-4o"}
    got_story = loaded.stage_run("storyboard")
    assert got_story.depends_on == ("intent",)
    assert got_story.status == StageRunStatus.PENDING


def test_persist_workflow_run_upsert_updates_state() -> None:
    """同一 run 二次 add 后,状态与 stage 变更必须被持久化(验证 upsert)。"""
    uow = build_uow()
    run = _build_two_stage_run()
    with uow:
        uow.workflow_runs.add(run)
        uow.commit()
    # 推进 intent 并再次保存
    intent = run.stage_run("intent")
    intent.start({})
    intent.succeed({"outline": "ok"})
    with uow:
        uow.workflow_runs.add(run)
        uow.commit()
    with uow:
        loaded = uow.workflow_runs.get(run.id)
        assert loaded.stage_run("intent").status == StageRunStatus.SUCCEEDED
        assert loaded.stage_run("intent").output_snapshot == {"outline": "ok"}
        # 未推进的 stage 仍为 PENDING
        assert loaded.stage_run("storyboard").status == StageRunStatus.PENDING


def test_get_missing_workflow_run_returns_none() -> None:
    uow = build_uow()
    with uow:
        assert uow.workflow_runs.get("nope") is None
