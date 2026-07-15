"""ModelTrial 上下文领域模型测试（§17.2）。"""
import pytest

from manju.domain.model_governance.dataset import (
    ModelEvaluationRubric,
    ModelTrialCase,
    ModelTrialDataset,
)
from manju.domain.model_governance.decision import ModelSelectionDecision
from manju.domain.model_governance.trial import (
    ModelProbeResult,
    ModelTrialResult,
    ModelTrialSession,
)
from manju.domain.model_governance.values import Modality


# ---------------------------------------------------------------------------
# ModelTrialSession / ModelTrialResult
# ---------------------------------------------------------------------------

def _session() -> ModelTrialSession:
    return ModelTrialSession.create(
        call_point_id="intent_classify", call_point_label="意图分析",
        modality=Modality.TEXT, input_text="龙傲天穿越到末世",
        model_ids=["qwen-max", "claude-opus-4-6", "gpt-5.5"],
    )


def test_create_session_rejects_empty_models() -> None:
    with pytest.raises(ValueError):
        ModelTrialSession.create(
            call_point_id="cp", call_point_label="l", modality=Modality.TEXT,
            input_text="x", model_ids=[],
        )


def test_create_session_rejects_duplicate_models() -> None:
    with pytest.raises(ValueError):
        ModelTrialSession.create(
            call_point_id="cp", call_point_label="l", modality=Modality.TEXT,
            input_text="x", model_ids=["a", "a"],
        )


def test_record_result_rejects_non_candidate() -> None:
    session = _session()
    with pytest.raises(ValueError):
        session.record_result(ModelTrialResult.create(model_id="unknown", platform="x"))


def test_record_result_rejects_duplicate() -> None:
    session = _session()
    session.record_result(ModelTrialResult.create(model_id="qwen-max", platform="bailian"))
    with pytest.raises(ValueError):
        session.record_result(ModelTrialResult.create(model_id="qwen-max", platform="bailian"))


def test_is_complete_tracks_all_candidates() -> None:
    session = _session()
    assert session.is_complete is False
    for mid in session.model_ids:
        session.record_result(ModelTrialResult.create(model_id=mid, platform="p"))
    assert session.is_complete is True


def test_score_and_rank_prefers_highest_quality() -> None:
    session = _session()
    session.record_result(ModelTrialResult.create(
        model_id="qwen-max", platform="bailian", output="a",
        latency_ms=100, cost_cny=0.01, quality_score=8.0,
    ))
    session.record_result(ModelTrialResult.create(
        model_id="claude-opus-4-6", platform="aipro", output="b",
        latency_ms=200, cost_cny=0.05, quality_score=9.5,
    ))
    session.record_result(ModelTrialResult.create(
        model_id="gpt-5.5", platform="aipro", output="", error="超时 (55s)",
    ))

    session.score_results(quality_weight=1.0)
    ranked = session.ranked_results()
    assert [r.model_id for r in ranked] == ["claude-opus-4-6", "qwen-max"]
    assert session.best_result().model_id == "claude-opus-4-6"


def test_score_with_latency_penalty_can_flip_ranking() -> None:
    session = _session()
    session.record_result(ModelTrialResult.create(
        model_id="qwen-max", platform="bailian", output="a",
        latency_ms=100, cost_cny=0.0, quality_score=9.0,
    ))
    session.record_result(ModelTrialResult.create(
        model_id="claude-opus-4-6", platform="aipro", output="b",
        latency_ms=2000, cost_cny=0.0, quality_score=9.2,
    ))
    # 高耗时惩罚足够大时，低延迟模型胜出
    session.score_results(quality_weight=1.0, latency_weight=5.0)
    assert session.best_result().model_id == "qwen-max"


def test_failed_results_excluded_from_ranking() -> None:
    session = _session()
    session.record_result(ModelTrialResult.create(
        model_id="qwen-max", platform="bailian", error="HTTP 503",
    ))
    session.score_results()
    assert session.ranked_results() == []
    assert session.best_result() is None


# ---------------------------------------------------------------------------
# ModelSelectionDecision
# ---------------------------------------------------------------------------

def test_decision_from_best_result() -> None:
    session = _session()
    session.record_result(ModelTrialResult.create(
        model_id="qwen-max", platform="bailian", quality_score=8.0, output="a",
    ))
    session.score_results()
    best = session.best_result()
    decision = ModelSelectionDecision.create(
        call_point_id=session.call_point_id, provider_id=best.platform,
        model_id=best.model_id, trial_session_id=session.id, trial_result_id=best.id,
        comprehensive_score=best.comprehensive_score, reason="综合分最高",
    )
    assert decision.model_id == "qwen-max"
    assert decision.trial_session_id == session.id


def test_decision_requires_ids() -> None:
    with pytest.raises(ValueError):
        ModelSelectionDecision.create(call_point_id="", provider_id="p", model_id="m")


# ---------------------------------------------------------------------------
# ModelProbeResult
# ---------------------------------------------------------------------------

def test_probe_success_and_failure_paths() -> None:
    probe = ModelProbeResult.create(
        provider_id="bailian", model_id="qwen-max", modality=Modality.TEXT,
        request_snapshot={"prompt": "hi"},
    )
    assert probe.succeeded is True
    probe.fail_authentication("401 invalid key", latency_ms=12)
    assert probe.succeeded is False
    assert probe.authentication_error == "401 invalid key"

    ok = ModelProbeResult.create(provider_id="p", model_id="m", modality=Modality.IMAGE)
    ok.succeed({"image_uri": "x"}, latency_ms=80)
    assert ok.succeeded is True
    assert ok.response_snapshot == {"image_uri": "x"}


# ---------------------------------------------------------------------------
# ModelTrialDataset / ModelTrialCase / ModelEvaluationRubric
# ---------------------------------------------------------------------------

def test_rubric_normalizes_and_weights() -> None:
    rubric = ModelEvaluationRubric(dimension_weights={"钩子": 3.0, "节奏": 1.0})
    norm = rubric.normalized_weights()
    assert norm["钩子"] == pytest.approx(0.75)
    score = rubric.weighted_score({"钩子": 8.0, "节奏": 4.0})
    assert score == pytest.approx(0.75 * 8.0 + 0.25 * 4.0)


def test_rubric_rejects_negative_weight() -> None:
    with pytest.raises(ValueError):
        ModelEvaluationRubric(dimension_weights={"x": -1.0})


def test_dataset_add_cases_and_reject_duplicates() -> None:
    dataset = ModelTrialDataset.create(
        call_point_id="intent_classify", name="意图分析评测集", modality=Modality.TEXT,
    )
    case = ModelTrialCase.create(input_text="样本一", expected_output="题材=末世")
    dataset.add_case(case)
    assert dataset.case_count == 1
    with pytest.raises(ValueError):
        dataset.add_case(case)


def test_dataset_set_rubric() -> None:
    dataset = ModelTrialDataset.create(
        call_point_id="cp", name="n", modality=Modality.TEXT,
    )
    rubric = ModelEvaluationRubric(dimension_weights={"质量": 1.0})
    dataset.set_rubric(rubric)
    assert dataset.rubric.total_weight == 1.0
