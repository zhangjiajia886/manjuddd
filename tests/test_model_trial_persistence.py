"""ModelTrial 上下文持久化测试（§17.2）。"""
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
from manju.infrastructure.database import Base, build_engine, build_session_factory
from manju.infrastructure.sqlalchemy_uow import SQLAlchemyUnitOfWork


def build_uow() -> SQLAlchemyUnitOfWork:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    return SQLAlchemyUnitOfWork(build_session_factory(engine))


def test_persist_trial_session_with_results() -> None:
    uow = build_uow()
    session = ModelTrialSession.create(
        call_point_id="intent_classify", call_point_label="意图分析",
        modality=Modality.TEXT, input_text="龙傲天穿越末世",
        model_ids=["qwen-max", "claude-opus-4-6"],
    )
    session.record_result(ModelTrialResult.create(
        model_id="qwen-max", platform="bailian", output="题材=末世",
        latency_ms=120, cost_cny=0.01, quality_score=8.0, prompt_tokens=50,
        completion_tokens=80, raw_response={"usage": {"total_tokens": 130}},
    ))
    session.record_result(ModelTrialResult.create(
        model_id="claude-opus-4-6", platform="aipro", error="HTTP 503",
    ))
    session.score_results(quality_weight=1.0)

    with uow:
        uow.model_trial_sessions.add(session)
        uow.commit()

    with uow:
        loaded = uow.model_trial_sessions.get(session.id)

    assert loaded is not None
    assert loaded.call_point_id == "intent_classify"
    assert loaded.model_ids == ("qwen-max", "claude-opus-4-6")
    assert len(loaded.results) == 2
    qwen = next(r for r in loaded.results if r.model_id == "qwen-max")
    assert qwen.quality_score == 8.0
    assert qwen.comprehensive_score is not None
    assert qwen.raw_response == {"usage": {"total_tokens": 130}}
    failed = next(r for r in loaded.results if r.model_id == "claude-opus-4-6")
    assert failed.succeeded is False
    assert failed.error == "HTTP 503"


def test_list_sessions_for_call_point_orders_desc() -> None:
    uow = build_uow()
    for i in range(3):
        s = ModelTrialSession.create(
            call_point_id="cp", call_point_label="l", modality=Modality.TEXT,
            input_text=f"input-{i}", model_ids=[f"m{i}"],
        )
        with uow:
            uow.model_trial_sessions.add(s)
            uow.commit()

    with uow:
        sessions = uow.model_trial_sessions.list_for_call_point("cp", limit=2)

    assert len(sessions) == 2


def test_persist_probe_result() -> None:
    uow = build_uow()
    probe = ModelProbeResult.create(
        provider_id="bailian", model_id="qwen-max", modality=Modality.TEXT,
        request_snapshot={"prompt": "hi"},
    )
    probe.fail_authentication("401 invalid key", latency_ms=15)

    with uow:
        uow.model_probe_results.add(probe)
        uow.commit()

    with uow:
        loaded = uow.model_probe_results.get(probe.id)

    assert loaded is not None
    assert loaded.authentication_error == "401 invalid key"
    assert loaded.succeeded is False
    assert loaded.request_snapshot == {"prompt": "hi"}


def test_persist_dataset_with_cases_and_rubric() -> None:
    uow = build_uow()
    dataset = ModelTrialDataset.create(
        call_point_id="intent_classify", name="意图评测集", modality=Modality.TEXT,
        rubric=ModelEvaluationRubric(dimension_weights={"钩子": 3.0, "节奏": 1.0}),
    )
    dataset.add_case(ModelTrialCase.create(
        input_text="样本一", expected_output="题材=末世", tags=("末世",)
    ))
    dataset.add_case(ModelTrialCase.create(input_text="样本二"))

    with uow:
        uow.model_trial_datasets.add(dataset)
        uow.commit()

    with uow:
        loaded = uow.model_trial_datasets.get(dataset.id)

    assert loaded is not None
    assert loaded.case_count == 2
    assert loaded.rubric.dimension_weights == {"钩子": 3.0, "节奏": 1.0}
    case_one = next(c for c in loaded.cases if c.input_text == "样本一")
    assert case_one.expected_output == "题材=末世"
    assert case_one.tags == ("末世",)


def test_persist_selection_decision_and_find_latest() -> None:
    uow = build_uow()
    d1 = ModelSelectionDecision.create(
        call_point_id="intent_classify", provider_id="bailian", model_id="qwen-max",
        comprehensive_score=8.0, reason="第一次",
    )
    d2 = ModelSelectionDecision.create(
        call_point_id="intent_classify", provider_id="aipro", model_id="claude-opus-4-6",
        comprehensive_score=9.0, reason="第二次更优",
    )

    with uow:
        uow.model_selection_decisions.add(d1)
        uow.commit()
    with uow:
        uow.model_selection_decisions.add(d2)
        uow.commit()

    with uow:
        latest = uow.model_selection_decisions.find_latest_for_call_point("intent_classify")
        by_id = uow.model_selection_decisions.get(d1.id)

    assert latest is not None
    assert latest.model_id == "claude-opus-4-6"
    assert by_id is not None
    assert by_id.reason == "第一次"
