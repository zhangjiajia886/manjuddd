import pytest

from manju.domain.candidate import (
    AutoQualityScore,
    CandidateSet,
    CandidateSetStatus,
    CandidateStatus,
    RejectReason,
    SelectionDecision,
)


def _set_with_candidates(n: int = 3) -> tuple[CandidateSet, list]:
    cs = CandidateSet.create(shot_id="shot-1")
    candidates = [cs.add_candidate(artifact_id=f"artifact-{i}") for i in range(n)]
    return cs, candidates


def test_candidate_artifact_must_reference_artifact() -> None:
    cs = CandidateSet.create(shot_id="shot-1")
    with pytest.raises(ValueError, match="must reference an Artifact"):
        cs.add_candidate(artifact_id="")


def test_shot_can_generate_multiple_candidates() -> None:
    cs, candidates = _set_with_candidates(3)
    assert len(cs.candidates) == 3
    assert all(c.status == CandidateStatus.PENDING for c in candidates)
    assert cs.status == CandidateSetStatus.OPEN


def test_auto_quality_score_range_validation() -> None:
    with pytest.raises(ValueError, match="between 0 and 100"):
        AutoQualityScore(overall=120)


def test_best_by_score_picks_highest() -> None:
    cs, candidates = _set_with_candidates(3)
    cs.score_candidate(candidates[0].id, AutoQualityScore(overall=60))
    cs.score_candidate(candidates[1].id, AutoQualityScore(overall=90))
    cs.score_candidate(candidates[2].id, AutoQualityScore(overall=75))

    assert cs.best_by_score().id == candidates[1].id


def test_best_by_score_none_when_unscored() -> None:
    cs, _ = _set_with_candidates(2)
    assert cs.best_by_score() is None


def test_select_binds_single_artifact_and_rejects_others() -> None:
    cs, candidates = _set_with_candidates(3)

    decision = cs.select(
        candidates[1].id, decision_by="director-1", decision_reason="构图最佳"
    )

    assert cs.is_decided is True
    assert cs.selected_artifact_id == candidates[1].artifact_id
    assert cs.selected_candidate.id == candidates[1].id
    # 其余候选被淘汰
    assert candidates[0].status == CandidateStatus.REJECTED
    assert candidates[2].status == CandidateStatus.REJECTED
    assert candidates[0].reject_reason is not None
    # 决策可追踪
    assert isinstance(decision, SelectionDecision)
    assert decision.decision_by == "director-1"
    assert decision.decision_reason == "构图最佳"
    assert decision.selected_candidate_id == candidates[1].id


def test_only_one_selected_candidate() -> None:
    cs, candidates = _set_with_candidates(3)
    cs.select(candidates[0].id, decision_by="director-1")

    selected = [c for c in cs.candidates if c.status == CandidateStatus.SELECTED]
    assert len(selected) == 1


def test_rejected_candidate_does_not_overwrite_shot() -> None:
    cs, candidates = _set_with_candidates(2)
    cs.select(candidates[0].id, decision_by="director-1")

    # 被淘汰候选的 artifact 不是绑定到 Shot 的 selected
    assert cs.selected_artifact_id != candidates[1].artifact_id
    assert candidates[1].is_rejected is True


def test_cannot_select_twice() -> None:
    cs, candidates = _set_with_candidates(2)
    cs.select(candidates[0].id, decision_by="director-1")
    with pytest.raises(ValueError, match="already decided"):
        cs.select(candidates[1].id, decision_by="director-2")


def test_cannot_add_candidate_after_decided() -> None:
    cs, candidates = _set_with_candidates(2)
    cs.select(candidates[0].id, decision_by="director-1")
    with pytest.raises(ValueError, match="decided candidate set"):
        cs.add_candidate(artifact_id="artifact-x")


def test_custom_reject_reason_recorded() -> None:
    cs, candidates = _set_with_candidates(2)
    reason = RejectReason(code="off_model", description="角色脸不符")
    cs.select(candidates[0].id, decision_by="director-1", reject_reason=reason)

    assert candidates[1].reject_reason.code == "off_model"


def test_reject_reason_requires_code() -> None:
    with pytest.raises(ValueError, match="RejectReason.code is required"):
        RejectReason(code="")


def test_selection_decision_requires_decision_by() -> None:
    cs, candidates = _set_with_candidates(1)
    with pytest.raises(ValueError, match="decision_by is required"):
        cs.select(candidates[0].id, decision_by="")
