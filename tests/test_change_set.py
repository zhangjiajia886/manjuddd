"""ProposedChangeSet 领域与 ChangeSetService 测试（§24 / §30）。

覆盖：高风险自动判定、高风险必审批后才能应用、低风险可直接应用、未审批/驳回不得应用、
ContractValidator 校验失败拒绝收单、应用经 ChangeApplier 落地（Agent 不直写）。
"""
import pytest

from manju.application.agent_orchestration.change_set_service import (
    ChangeSetService,
    ChangeSetValidationError,
    RecordingChangeApplier,
)
from manju.application.contract_validator import ContractValidator
from manju.domain.change_set import (
    ChangeOperation,
    ChangeOperationType,
    ChangeSetStatus,
    ProposedChangeSet,
)


def _cs(operations: list[ChangeOperation]) -> ProposedChangeSet:
    return ProposedChangeSet.propose(
        target_aggregate_type="storyboard",
        target_aggregate_id="sb-1",
        operations=operations,
        reason="agent 建议",
        generated_by_agent_policy="storyboard_director_v1",
    )


# --- 高风险自动判定 ---------------------------------------------------------

def test_update_visual_bible_is_high_risk() -> None:
    cs = _cs([ChangeOperation(op_type=ChangeOperationType.UPDATE_VISUAL_BIBLE)])
    assert cs.requires_approval is True


def test_attach_replacing_locked_artifact_is_high_risk() -> None:
    cs = _cs([ChangeOperation(
        op_type=ChangeOperationType.ATTACH_ARTIFACT,
        payload={"replaces_locked": True},
    )])
    assert cs.requires_approval is True


def test_bulk_shot_reorder_is_high_risk() -> None:
    cs = _cs([ChangeOperation(
        op_type=ChangeOperationType.MARK_FOR_RERUN,
        payload={"affected_count": 8},
    )])
    assert cs.requires_approval is True


def test_final_video_change_is_high_risk() -> None:
    cs = _cs([ChangeOperation(
        op_type=ChangeOperationType.ATTACH_ARTIFACT,
        payload={"affects_final_video": True},
    )])
    assert cs.requires_approval is True


def test_low_risk_add_shot_not_requiring_approval() -> None:
    cs = _cs([ChangeOperation(
        op_type=ChangeOperationType.ADD_SHOT, payload={"affected_count": 1}
    )])
    assert cs.requires_approval is False


# --- 状态机与应用约束 -------------------------------------------------------

def test_high_risk_must_be_approved_before_apply() -> None:
    cs = _cs([ChangeOperation(op_type=ChangeOperationType.UPDATE_CHARACTER_PROFILE)])
    with pytest.raises(ValueError, match="must be approved"):
        cs.ensure_applicable()


def test_rejected_cannot_apply() -> None:
    cs = _cs([ChangeOperation(op_type=ChangeOperationType.ADD_SCENE)])
    cs.reject(reviewer_id="rev-1", comment="不合理")
    with pytest.raises(ValueError, match="rejected"):
        cs.ensure_applicable()


def test_cannot_apply_twice() -> None:
    cs = _cs([ChangeOperation(op_type=ChangeOperationType.ADD_SCENE)])
    cs.mark_applied()
    assert cs.status == ChangeSetStatus.APPLIED
    with pytest.raises(ValueError, match="already applied"):
        cs.mark_applied()


def test_empty_operations_rejected() -> None:
    with pytest.raises(ValueError, match="at least one operation"):
        _cs([])


# --- 服务编排：校验、审批、应用 ---------------------------------------------

def test_service_apply_high_risk_after_approval() -> None:
    applier = RecordingChangeApplier()
    svc = ChangeSetService(applier=applier)
    cs = _cs([
        ChangeOperation(op_type=ChangeOperationType.UPDATE_VISUAL_BIBLE),
        ChangeOperation(op_type=ChangeOperationType.UPDATE_SHOT_PROMPT,
                        payload={"shot_id": "s1", "image_prompt": "x"}),
    ])
    svc.submit(cs)
    # 未审批不得应用
    with pytest.raises(ValueError, match="must be approved"):
        svc.apply(cs)
    cs.approve(reviewer_id="rev-1")
    svc.apply(cs)
    assert cs.status == ChangeSetStatus.APPLIED
    # 两条操作均经 applier 落地（Agent 不直写）
    assert len(applier.applied) == 2
    assert ("sb-1", ChangeOperationType.UPDATE_VISUAL_BIBLE) in applier.applied


def test_service_apply_low_risk_directly() -> None:
    applier = RecordingChangeApplier()
    svc = ChangeSetService(applier=applier)
    cs = _cs([ChangeOperation(op_type=ChangeOperationType.ADD_SHOT,
                              payload={"affected_count": 1})])
    svc.submit(cs)
    svc.apply(cs)  # 低风险无需审批
    assert cs.status == ChangeSetStatus.APPLIED


def test_service_submit_validation_failure_rejected() -> None:
    validator = ContractValidator(
        input_schema={
            "type": "object",
            "required": ["shot_id"],
            "properties": {"shot_id": {"type": "string"}},
        }
    )
    svc = ChangeSetService(
        applier=RecordingChangeApplier(),
        validators={ChangeOperationType.UPDATE_SHOT_PROMPT: validator},
    )
    cs = _cs([ChangeOperation(op_type=ChangeOperationType.UPDATE_SHOT_PROMPT, payload={})])
    with pytest.raises(ChangeSetValidationError):
        svc.submit(cs)
