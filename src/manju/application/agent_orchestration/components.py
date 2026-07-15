from manju.application.agent_orchestration.policy import (
    HermesAgentPolicy,
    WorkflowRouter,
)
from manju.application.agent_orchestration.types import (
    HermesDecision,
    HermesDecisionType,
    HermesIntent,
    HermesTrace,
    ResolvedEntities,
    StageExecutionRequest,
)
from manju.domain.artifact import Artifact, ArtifactStatus

_REQUIRED_ENTITIES: dict[HermesIntent, tuple[str, ...]] = {
    HermesIntent.RERUN_SHOT_IMAGE: ("project_id", "episode_id", "shot_id"),
    HermesIntent.GENERATE_SCRIPT: ("project_id", "episode_id"),
    HermesIntent.APPROVE_ARTIFACT: ("project_id", "artifact_id"),
}


class DomainContextBuilder:
    def build(
        self,
        entities: ResolvedEntities,
        extra: dict[str, object] | None = None,
    ) -> dict[str, object]:
        context: dict[str, object] = {
            "project_id": entities.project_id,
            "episode_id": entities.episode_id,
            "shot_id": entities.shot_id,
            "artifact_id": entities.artifact_id,
        }
        if extra:
            context.update(extra)
        return context


class PolicyGuard:
    def __init__(self, policy: HermesAgentPolicy) -> None:
        self._policy = policy

    def check_intent(self, intent: HermesIntent) -> str | None:
        if not self._policy.allows_intent(intent):
            return f"意图 {intent} 不在 HermesAgentPolicy 允许范围内"
        return None

    def check_stage(self, stage_name: str) -> str | None:
        if not self._policy.allows_stage(stage_name):
            return f"阶段 {stage_name} 不在 HermesAgentPolicy 可路由范围内"
        return None

    def check_artifact_lock(self, artifact: Artifact | None) -> str | None:
        if artifact is not None and artifact.status == ArtifactStatus.LOCKED:
            return "目标 Artifact 已锁定，拒绝普通覆盖"
        return None


class StageRequestPlanner:
    def plan(
        self,
        workflow_run_id: str,
        stage_name: str,
        intent: HermesIntent,
        entities: ResolvedEntities,
        context: dict[str, object],
    ) -> StageExecutionRequest:
        if intent == HermesIntent.RERUN_SHOT_IMAGE:
            target_type, target_id = "shot", entities.shot_id or ""
        elif entities.episode_id:
            target_type, target_id = "episode", entities.episode_id
        else:
            target_type, target_id = "project", entities.project_id or ""

        return StageExecutionRequest(
            workflow_run_id=workflow_run_id,
            stage_name=stage_name,
            target_type=target_type,
            target_id=target_id,
            intent=intent,
            context=context,
        )


class ResultSummarizer:
    def summarize(self, intent: HermesIntent, stage_outputs: list[dict[str, object]]) -> str:
        if not stage_outputs:
            return f"意图 {intent} 已处理，但没有阶段输出。"
        lines = [f"意图 {intent} 执行完成，共 {len(stage_outputs)} 个阶段输出："]
        for index, output in enumerate(stage_outputs, start=1):
            stage_name = output.get("stage_name", "unknown")
            lines.append(f"{index}. {stage_name}")
        return "\n".join(lines)


def required_entities(intent: HermesIntent) -> tuple[str, ...]:
    return _REQUIRED_ENTITIES.get(intent, ())


__all__ = [
    "DomainContextBuilder",
    "PolicyGuard",
    "StageRequestPlanner",
    "ResultSummarizer",
    "WorkflowRouter",
    "HermesDecision",
    "HermesDecisionType",
    "HermesTrace",
    "required_entities",
]
