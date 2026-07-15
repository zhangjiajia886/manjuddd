from dataclasses import dataclass, field

from manju.application.agent_orchestration.types import HermesIntent


@dataclass(frozen=True)
class HermesAgentPolicy:
    policy_id: str = "default_hermes_policy"
    policy_version: int = 1
    allowed_intents: frozenset[HermesIntent] = field(
        default_factory=lambda: frozenset(
            {
                HermesIntent.CREATE_PROJECT,
                HermesIntent.GENERATE_SCRIPT,
                HermesIntent.RERUN_SHOT_IMAGE,
                HermesIntent.RERUN_STAGE,
                HermesIntent.APPROVE_ARTIFACT,
                HermesIntent.COMPARE_MODEL,
            }
        )
    )
    routable_stages: frozenset[str] = field(
        default_factory=lambda: frozenset(
            {"intent", "structure", "episode_script", "storyboard", "image_generate"}
        )
    )

    def allows_intent(self, intent: HermesIntent) -> bool:
        return intent in self.allowed_intents

    def allows_stage(self, stage_name: str) -> bool:
        return stage_name in self.routable_stages


_INTENT_STAGE_MAP: dict[HermesIntent, str] = {
    HermesIntent.RERUN_SHOT_IMAGE: "image_generate",
    HermesIntent.GENERATE_SCRIPT: "episode_script",
}


class WorkflowRouter:
    def route(self, intent: HermesIntent, stage_name: str | None = None) -> str | None:
        if stage_name:
            return stage_name
        return _INTENT_STAGE_MAP.get(intent)
