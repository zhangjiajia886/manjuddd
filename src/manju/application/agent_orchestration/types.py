from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class HermesIntent(StrEnum):
    CREATE_PROJECT = "create_project"
    GENERATE_SCRIPT = "generate_script"
    RERUN_SHOT_IMAGE = "rerun_shot_image"
    RERUN_STAGE = "rerun_stage"
    APPROVE_ARTIFACT = "approve_artifact"
    COMPARE_MODEL = "compare_model"
    UNKNOWN = "unknown"


class HermesDecisionType(StrEnum):
    EXECUTE = "execute"
    ASK_FOR_INFO = "ask_for_info"
    REJECT = "reject"
    SUMMARY = "summary"


@dataclass(frozen=True)
class ResolvedEntities:
    project_id: str | None = None
    episode_id: str | None = None
    shot_id: str | None = None
    artifact_id: str | None = None
    stage_name: str | None = None

    def missing(self, required: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(name for name in required if getattr(self, name) is None)


@dataclass(frozen=True)
class StageExecutionRequest:
    workflow_run_id: str
    stage_name: str
    target_type: str
    target_id: str
    intent: HermesIntent
    context: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class HermesDecision:
    decision_type: HermesDecisionType
    intent: HermesIntent
    message: str
    entities: ResolvedEntities | None = None
    missing_fields: tuple[str, ...] = ()
    stage_request: StageExecutionRequest | None = None


@dataclass
class HermesTrace:
    id: str
    user_input: str
    intent: HermesIntent
    decision_type: HermesDecisionType
    entities: ResolvedEntities | None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def from_decision(cls, user_input: str, decision: HermesDecision) -> "HermesTrace":
        return cls(
            id=str(uuid4()),
            user_input=user_input,
            intent=decision.intent,
            decision_type=decision.decision_type,
            entities=decision.entities,
        )
