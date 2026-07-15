from manju.application.agent_orchestration.hermes_agent import HermesAgent
from manju.application.agent_orchestration.policy import HermesAgentPolicy
from manju.application.agent_orchestration.types import (
    HermesDecisionType,
    HermesIntent,
)
from manju.domain.artifact import Artifact, ArtifactType


def build_context() -> dict[str, object]:
    return {
        "project_id": "project-1",
        "episode_id": "episode-3",
        "workflow_run_id": "workflow-run-1",
    }


def test_rerun_shot_face_is_classified_as_rerun_shot_image() -> None:
    agent = HermesAgent()

    decision = agent.handle("第 8 镜脸崩了重跑", context=build_context())

    assert decision.intent == HermesIntent.RERUN_SHOT_IMAGE


def test_can_resolve_project_episode_shot() -> None:
    agent = HermesAgent()

    decision = agent.handle("第 8 镜脸崩了重跑", context=build_context())

    assert decision.entities.project_id == "project-1"
    assert decision.entities.episode_id == "episode-3"
    assert decision.entities.shot_id == "shot-8"


def test_missing_project_or_episode_asks_for_info() -> None:
    agent = HermesAgent()

    decision = agent.handle("第 8 镜脸崩了重跑", context={"project_id": "project-1"})

    assert decision.decision_type == HermesDecisionType.ASK_FOR_INFO
    assert "episode_id" in decision.missing_fields
    assert decision.entities.shot_id == "shot-8"


def test_locked_artifact_rejects_plain_overwrite() -> None:
    locked = Artifact.create(
        artifact_type=ArtifactType.IMAGE,
        uri="storage://shot-8.png",
        owner_type="shot",
        owner_id="shot-8",
        created_by_step_run_id="step-1",
    )
    locked.lock()
    agent = HermesAgent(artifact_lookup=lambda artifact_id: locked)

    context = build_context() | {"shot_id": "shot-8", "artifact_id": locked.id}
    decision = agent.handle("第 8 镜脸崩了重跑", context=context)

    assert decision.decision_type == HermesDecisionType.REJECT
    assert "锁定" in decision.message


def test_allowed_execution_generates_stage_request() -> None:
    agent = HermesAgent()

    context = build_context() | {"shot_id": "shot-8"}
    decision = agent.handle("第 8 镜脸崩了重跑", context=context)

    assert decision.decision_type == HermesDecisionType.EXECUTE
    assert decision.stage_request is not None
    assert decision.stage_request.stage_name == "image_generate"
    assert decision.stage_request.target_type == "shot"
    assert decision.stage_request.target_id == "shot-8"


def test_result_can_be_summarized() -> None:
    agent = HermesAgent()

    decision = agent.summarize_result(
        HermesIntent.RERUN_SHOT_IMAGE,
        [{"stage_name": "image_generate"}],
    )

    assert decision.decision_type == HermesDecisionType.SUMMARY
    assert "image_generate" in decision.message


def test_policy_can_restrict_allowed_intents_and_stages() -> None:
    restrictive_policy = HermesAgentPolicy(
        allowed_intents=frozenset({HermesIntent.GENERATE_SCRIPT}),
        routable_stages=frozenset({"episode_script"}),
    )
    agent = HermesAgent(policy=restrictive_policy)

    decision = agent.handle("第 8 镜脸崩了重跑", context=build_context())

    assert decision.decision_type == HermesDecisionType.REJECT


def test_hermes_records_traces() -> None:
    agent = HermesAgent()

    agent.handle("第 8 镜脸崩了重跑", context=build_context() | {"shot_id": "shot-8"})

    assert len(agent.traces) == 1
    assert agent.traces[0].intent == HermesIntent.RERUN_SHOT_IMAGE
