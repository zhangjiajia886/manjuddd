from manju.application.contract_validator import (
    ContractValidator,
    StageContractEnforcer,
)
from manju.domain.workflow import StageRun, StageRunStatus


def build_stage_run() -> StageRun:
    return StageRun(
        id="stage-run-1",
        workflow_run_id="workflow-run-1",
        stage_name="script",
        executor="EpisodeScriptStageExecutor",
        agent_policy_id="plan_agent_policy",
    )


def test_json_schema_input_validation_success() -> None:
    validator = ContractValidator(
        input_schema={
            "type": "object",
            "required": ["project_id", "episode_id"],
            "properties": {
                "project_id": {"type": "string"},
                "episode_id": {"type": "string"},
            },
        }
    )

    result = validator.validate_input({"project_id": "p-1", "episode_id": "e-1"})

    assert result.valid is True
    assert result.validated_payload == {"project_id": "p-1", "episode_id": "e-1"}


def test_json_schema_missing_required_field_fails() -> None:
    validator = ContractValidator(
        input_schema={
            "type": "object",
            "required": ["project_id", "episode_id"],
            "properties": {},
        }
    )

    result = validator.validate_input({"project_id": "p-1"})

    assert result.valid is False
    assert any("episode_id" in error for error in result.errors)


def test_json_schema_type_mismatch_fails() -> None:
    validator = ContractValidator(
        output_schema={
            "type": "object",
            "properties": {"shot_count": {"type": "integer"}},
        }
    )

    result = validator.validate_output({"shot_count": "ten"})

    assert result.valid is False
    assert any("shot_count" in error for error in result.errors)


def test_pydantic_model_validation() -> None:
    from pydantic import BaseModel

    class ScriptOutput(BaseModel):
        script: str
        shot_count: int

    validator = ContractValidator(pydantic_output_model=ScriptOutput)

    ok = validator.validate_output({"script": "...", "shot_count": 12})
    assert ok.valid is True
    assert ok.validated_payload == {"script": "...", "shot_count": 12}

    bad = validator.validate_output({"script": "..."})
    assert bad.valid is False


def test_no_schema_passes_through() -> None:
    validator = ContractValidator()
    result = validator.validate_input({"anything": 1})
    assert result.valid is True


def test_enforcer_marks_stage_failed_on_invalid_output() -> None:
    validator = ContractValidator(
        output_schema={
            "type": "object",
            "required": ["script"],
            "properties": {"script": {"type": "string"}},
        }
    )
    enforcer = StageContractEnforcer(validator=validator)
    stage_run = build_stage_run()
    stage_run.start()

    result = enforcer.enforce_output(stage_run, {"wrong_field": "x"})

    assert result.valid is False
    assert stage_run.status == StageRunStatus.FAILED
    assert "output contract validation failed" in stage_run.error_message
    assert enforcer.validation_snapshots[-1]["valid"] is False


def test_enforcer_keeps_stage_running_on_valid_output() -> None:
    validator = ContractValidator(
        output_schema={
            "type": "object",
            "required": ["script"],
            "properties": {"script": {"type": "string"}},
        }
    )
    enforcer = StageContractEnforcer(validator=validator)
    stage_run = build_stage_run()
    stage_run.start()

    result = enforcer.enforce_output(stage_run, {"script": "..."})

    assert result.valid is True
    assert stage_run.status == StageRunStatus.RUNNING
    assert enforcer.validation_snapshots[-1]["valid"] is True


def test_enforcer_records_validation_snapshot_for_input() -> None:
    validator = ContractValidator(
        input_schema={"type": "object", "required": ["project_id"], "properties": {}}
    )
    enforcer = StageContractEnforcer(validator=validator)
    stage_run = build_stage_run()
    stage_run.start()

    enforcer.enforce_input(stage_run, {"project_id": "p-1"})

    assert enforcer.validation_snapshots[-1]["contract"] == "input"
    assert enforcer.validation_snapshots[-1]["valid"] is True
