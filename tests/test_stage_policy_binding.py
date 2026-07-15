import pytest

from manju.domain.agent_policy import AgentPolicy
from manju.domain.prompt_template import PromptTemplate
from manju.domain.workflow import WorkflowStage, WorkflowTemplate
from manju.infrastructure.in_memory import InMemoryUnitOfWork


def test_stage_definition_requires_agent_policy_id() -> None:
    with pytest.raises(ValueError, match="agent_policy_id"):
        WorkflowStage(
            stage_name="script",
            stage_type="EPISODE_LEVEL",
            executor="EpisodeScriptStageExecutor",
            agent_type="PlanAgent",
            agent_policy_id="",
        )


def test_workflow_run_carries_policy_and_template_bindings() -> None:
    template = WorkflowTemplate.create(
        template_id="standard",
        version=1,
        name="标准流",
        platform="douyin",
        stages=[
            WorkflowStage(
                stage_name="script",
                stage_type="EPISODE_LEVEL",
                executor="EpisodeScriptStageExecutor",
                agent_type="PlanAgent",
                agent_policy_id="plan_agent_policy",
                prompt_template_id="script_prompt",
            ),
        ],
    )

    run = template.create_run(project_id="p-1", episode_id="e-1")
    stage_run = run.stage_run("script")

    assert stage_run.agent_policy_id == "plan_agent_policy"
    assert stage_run.prompt_template_id == "script_prompt"


def test_stage_run_saves_policy_and_template_snapshots() -> None:
    policy = AgentPolicy.create(
        policy_id="plan_agent_policy",
        policy_version=1,
        allowed_actions={"generate_script"},
    )
    prompt = PromptTemplate.create(
        template_id="script_prompt",
        version=1,
        body="生成 {{project_id}} 的剧本。",
    )
    template = WorkflowTemplate.create(
        template_id="standard",
        version=1,
        name="标准流",
        platform="douyin",
        stages=[
            WorkflowStage(
                stage_name="script",
                stage_type="EPISODE_LEVEL",
                executor="EpisodeScriptStageExecutor",
                agent_type="PlanAgent",
                agent_policy_id="plan_agent_policy",
                prompt_template_id="script_prompt",
            ),
        ],
    )

    run = template.create_run(project_id="p-1", episode_id="e-1")
    stage_run = run.stage_run("script")
    stage_run.bind_snapshots(
        agent_policy_snapshot=policy.snapshot(),
        prompt_template_snapshot=prompt.snapshot(),
        model_binding_snapshot={"model": "gpt", "call_point": "script_generation"},
    )

    assert stage_run.agent_policy_snapshot["policy_id"] == "plan_agent_policy"
    assert stage_run.prompt_template_snapshot["template_id"] == "script_prompt"
    assert stage_run.model_binding_snapshot["model"] == "gpt"


def test_uow_exposes_policy_and_template_repositories() -> None:
    uow = InMemoryUnitOfWork()
    policy = AgentPolicy.create(policy_id="plan_agent_policy", policy_version=1)
    prompt = PromptTemplate.create(
        template_id="script_prompt", version=1, body="生成 {{x}}。"
    )

    uow.agent_policies.add(policy)
    uow.prompt_templates.add(prompt)

    assert uow.agent_policies.get("plan_agent_policy").policy_version == 1
    assert uow.prompt_templates.get("script_prompt").version == 1


def test_repository_returns_latest_version_when_unspecified() -> None:
    uow = InMemoryUnitOfWork()
    uow.agent_policies.add(AgentPolicy.create(policy_id="p", policy_version=1))
    uow.agent_policies.add(AgentPolicy.create(policy_id="p", policy_version=2))

    assert uow.agent_policies.get("p").policy_version == 2
    assert uow.agent_policies.get("p", policy_version=1).policy_version == 1
