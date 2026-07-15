"""批量模型评测 HTTP 端点（§17.3）。

POST /model-trials/run            对调用点并行试用多个候选模型并自动评分。
POST /model-trials/{id}/score     为某模型结果写入人工评分并重算综合分。
POST /model-trials/{id}/select    选出最佳模型形成决策，可选写入生产默认绑定。

候选模型经领域聚合 ModelTrialSession 汇集，绑定合法性由领域层 ModelBinding.create 校验。
"""
from fastapi import APIRouter, Depends, HTTPException, status

from manju.application.model_governance.trial_service import ScoreWeights
from manju.domain.model_governance.trial import ModelTrialSession
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    ManualScoreRequest,
    ModelSelectionDecisionResponse,
    ModelTrialResultResponse,
    ModelTrialSessionResponse,
    RunModelTrialRequest,
    ScoreWeightsInput,
    SelectBestRequest,
)

router = APIRouter(tags=["model-trials"])


def _to_weights(payload: ScoreWeightsInput | None) -> ScoreWeights:
    if payload is None:
        return ScoreWeights()
    return ScoreWeights(quality=payload.quality, latency=payload.latency, cost=payload.cost)


def _present_session(session: ModelTrialSession) -> ModelTrialSessionResponse:
    ranked = [r.model_id for r in session.ranked_results()]
    return ModelTrialSessionResponse(
        session_id=session.id,
        call_point_id=session.call_point_id,
        modality=str(session.modality),
        model_ids=list(session.model_ids),
        results=[
            ModelTrialResultResponse(
                model_id=r.model_id, platform=r.platform, output=r.output,
                output_type=r.output_type, latency_ms=r.latency_ms, cost_cny=r.cost_cny,
                prompt_tokens=r.prompt_tokens, completion_tokens=r.completion_tokens,
                quality_score=r.quality_score, comprehensive_score=r.comprehensive_score,
                error=r.error, succeeded=r.succeeded,
            )
            for r in session.results
        ],
        ranked_model_ids=ranked,
    )


def _require_session(container: Container, session_id: str) -> ModelTrialSession:
    session = container.trial_sessions.get(session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="trial session not found"
        )
    return session


@router.post(
    "/model-trials/run",
    response_model=ModelTrialSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def run_model_trial(
    payload: RunModelTrialRequest, container: Container = Depends(get_container)
) -> ModelTrialSessionResponse:
    call_point = container.model_call_points.get(payload.call_point_id)
    if call_point is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="model call point not found"
        )
    session = container.model_trial_service.run_trial(
        call_point_id=payload.call_point_id,
        call_point_label=call_point.name,
        call_point=call_point,
        input_text=payload.input_text,
        model_ids=payload.model_ids,
        score_weights=_to_weights(payload.score_weights),
    )
    container.trial_sessions[session.id] = session
    return _present_session(session)


@router.post(
    "/model-trials/{session_id}/score", response_model=ModelTrialSessionResponse
)
def score_model_trial(
    session_id: str, payload: ManualScoreRequest, container: Container = Depends(get_container)
) -> ModelTrialSessionResponse:
    session = _require_session(container, session_id)
    try:
        container.model_trial_service.apply_manual_score(
            session, payload.model_id, payload.score, _to_weights(payload.score_weights)
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _present_session(session)


@router.post(
    "/model-trials/{session_id}/select", response_model=ModelSelectionDecisionResponse
)
def select_best_model(
    session_id: str, payload: SelectBestRequest, container: Container = Depends(get_container)
) -> ModelSelectionDecisionResponse:
    session = _require_session(container, session_id)
    try:
        decision = container.model_trial_service.select_best(
            session, reason=payload.reason, decided_by=payload.decided_by
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    container.selection_decisions[decision.id] = decision

    binding_written = False
    if payload.write_binding:
        call_point = container.model_call_points.get(decision.call_point_id)
        provider = container.model_providers.get(decision.provider_id)
        capability = container.model_capabilities.get_for_model(
            decision.provider_id, decision.model_id
        )
        if call_point is None or provider is None or capability is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="cannot write binding: provider/capability not found",
            )
        try:
            binding = container.model_trial_service.build_binding_from_decision(
                decision, call_point, provider, capability, is_default=True
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        container.model_bindings.add(binding)
        binding_written = True

    return ModelSelectionDecisionResponse(
        decision_id=decision.id,
        call_point_id=decision.call_point_id,
        provider_id=decision.provider_id,
        model_id=decision.model_id,
        comprehensive_score=decision.comprehensive_score,
        reason=decision.reason,
        binding_written=binding_written,
    )
