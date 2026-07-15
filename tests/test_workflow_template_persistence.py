"""§21 WorkflowTemplate 独立持久化往返测试。

WorkflowTemplate 作为可复用工作流定义独立落库(区别于随 WorkflowRun 固化的快照)。
路径 Y:stages(WorkflowStage 值对象列表)随模板 JSON 整存。
验证显式列 + stages 整存的存取往返、按 template_id+version 查询、enabled 过滤、upsert。
"""
from manju.domain.workflow import WorkflowStage, WorkflowTemplate
from manju.infrastructure.database import Base, build_engine, build_session_factory
from manju.infrastructure.sqlalchemy_uow import SQLAlchemyUnitOfWork


def build_uow() -> SQLAlchemyUnitOfWork:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    return SQLAlchemyUnitOfWork(build_session_factory(engine))


def _build_template(template_id: str = "standard", version: int = 1) -> WorkflowTemplate:
    return WorkflowTemplate.create(
        template_id=template_id, version=version, name="标准流", platform="douyin",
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
                depends_on=("intent",), prompt_template_id="tpl-1",
                model_call_point_id="mcp-1",
            ),
        ],
    )


def test_workflow_template_round_trip_with_stages() -> None:
    uow = build_uow()
    tpl = _build_template()
    with uow:
        uow.workflow_templates.add(tpl)
        uow.commit()
    with uow:
        got = uow.workflow_templates.get(tpl.id)
        assert got is not None
        assert got.template_id == "standard"
        assert got.version == 1
        assert got.name == "标准流"
        assert got.platform == "douyin"
        assert got.enabled is True
        assert len(got.stages) == 2
        intent, story = got.stages
        assert intent.stage_name == "intent"
        assert intent.depends_on == ()
        assert story.stage_name == "storyboard"
        assert story.depends_on == ("intent",)
        assert story.approval_policy == "manual"
        assert story.prompt_template_id == "tpl-1"
        assert story.model_call_point_id == "mcp-1"


def test_workflow_template_get_by_template_id_and_version() -> None:
    uow = build_uow()
    v1 = _build_template(version=1)
    v2 = _build_template(version=2)
    with uow:
        uow.workflow_templates.add(v1)
        uow.workflow_templates.add(v2)
        uow.commit()
    with uow:
        got = uow.workflow_templates.get_by_template_id("standard", 2)
        assert got is not None
        assert got.id == v2.id
        assert got.version == 2
        assert uow.workflow_templates.get_by_template_id("standard", 99) is None


def test_workflow_template_list_enabled() -> None:
    uow = build_uow()
    enabled = _build_template(template_id="a")
    disabled = _build_template(template_id="b")
    disabled.enabled = False
    with uow:
        uow.workflow_templates.add(enabled)
        uow.workflow_templates.add(disabled)
        uow.commit()
    with uow:
        rows = uow.workflow_templates.list_enabled()
        assert {t.id for t in rows} == {enabled.id}


def test_workflow_template_upsert_updates_state() -> None:
    uow = build_uow()
    tpl = _build_template()
    with uow:
        uow.workflow_templates.add(tpl)
        uow.commit()
    tpl.enabled = False
    tpl.name = "停用流"
    with uow:
        uow.workflow_templates.add(tpl)
        uow.commit()
    with uow:
        got = uow.workflow_templates.get(tpl.id)
        assert got.enabled is False
        assert got.name == "停用流"


def test_workflow_template_get_missing() -> None:
    uow = build_uow()
    with uow:
        assert uow.workflow_templates.get("nope") is None
