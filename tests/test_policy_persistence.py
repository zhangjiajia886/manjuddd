from manju.domain.agent_policy import AgentPolicy, QualityGate
from manju.domain.prompt_template import PromptTemplate
from manju.infrastructure.database import (
    Base,
    build_engine,
    build_session_factory,
)
from manju.infrastructure.sqlalchemy_uow import SQLAlchemyUnitOfWork


def build_uow() -> SQLAlchemyUnitOfWork:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    return SQLAlchemyUnitOfWork(build_session_factory(engine))


def test_persist_and_load_agent_policy() -> None:
    uow = build_uow()
    policy = AgentPolicy.create(
        policy_id="plan_agent_policy",
        policy_version=1,
        allowed_actions={"generate_script"},
        forbidden_actions={"delete_project"},
        tool_allowlist={"rag_search"},
        model_call_points={"script_generation"},
        max_iterations=3,
        quality_gate=QualityGate(min_quality_score=0.7, max_retries=2),
    )

    with uow:
        uow.agent_policies.add(policy)
        uow.commit()

    with uow:
        loaded = uow.agent_policies.get("plan_agent_policy")

    assert loaded is not None
    assert loaded.policy_version == 1
    assert loaded.allowed_actions == frozenset({"generate_script"})
    assert loaded.forbidden_actions == frozenset({"delete_project"})
    assert loaded.tool_allowlist == frozenset({"rag_search"})
    assert loaded.max_iterations == 3
    assert loaded.quality_gate.min_quality_score == 0.7


def test_agent_policy_get_latest_version() -> None:
    uow = build_uow()
    with uow:
        uow.agent_policies.add(AgentPolicy.create(policy_id="p", policy_version=1))
        uow.agent_policies.add(AgentPolicy.create(policy_id="p", policy_version=3))
        uow.agent_policies.add(AgentPolicy.create(policy_id="p", policy_version=2))
        uow.commit()

    with uow:
        assert uow.agent_policies.get("p").policy_version == 3
        assert uow.agent_policies.get("p", policy_version=2).policy_version == 2


def test_persist_and_load_prompt_template() -> None:
    uow = build_uow()
    template = PromptTemplate.create(
        template_id="script_prompt",
        version=2,
        body="为 {{project_id}} 生成剧本。",
        output_schema={"type": "object", "required": ["script"]},
    )

    with uow:
        uow.prompt_templates.add(template)
        uow.commit()

    with uow:
        loaded = uow.prompt_templates.get("script_prompt")

    assert loaded is not None
    assert loaded.version == 2
    assert loaded.variables == ("project_id",)
    assert loaded.output_schema == {"type": "object", "required": ["script"]}
    assert loaded.render({"project_id": "p-1"}) == "为 p-1 生成剧本。"
