"""模型治理统计、对比、回放与 A/B 测试端点（§17.7）。

GET  /model-governance/{call_point_id}/stats        成本/耗时/失败率统计。
GET  /model-governance/{call_point_id}/scorecards   四维加权综合分排序。
GET  /model-governance/{call_point_id}/compare      同调用点模型横向对比。
POST /model-governance/{call_point_id}/select-default 据策略阈值选默认模型。
POST /golden-cases                                  创建黄金输入样本。
POST /golden-cases/replay                           dry/live 回放黄金样本。
POST /prompt-ab-tests                               提示词 A/B 测试。
"""
from fastapi import APIRouter, Depends, HTTPException, status

from manju.domain.model_governance.golden_case import GoldenCase, ReplayMode
from manju.domain.model_governance.governance_stats import ModelStats, ScorecardWeights
from manju.domain.model_governance.selection import ModelSelectionPolicy
from manju.domain.prompt_template import PromptTemplate
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    ABTestReportResponse,
    ABTestRequest,
    CreateGoldenCaseRequest,
    GoldenCaseResponse,
    ModelComparisonRowResponse,
    ModelScorecardResponse,
    ModelStatsResponse,
    ReplayGoldenCasesRequest,
    ReplayResultResponse,
    ScorecardWeightsInput,
    SelectDefaultModelRequest,
    VariantOutcomeResponse,
)

router = APIRouter(tags=["model-governance"])


def _stats_response(stats: ModelStats) -> ModelStatsResponse:
    return ModelStatsResponse(
        model_id=stats.model_id, provider_id=stats.provider_id,
        total_calls=stats.total_calls, success_calls=stats.success_calls,
        failed_calls=stats.failed_calls, success_rate=stats.success_rate,
        failure_rate=stats.failure_rate, avg_latency_ms=stats.avg_latency_ms,
        total_cost=stats.total_cost, avg_cost=stats.avg_cost,
    )


def _weights(payload: ScorecardWeightsInput | None) -> ScorecardWeights:
    if payload is None:
        return ScorecardWeights()
    return ScorecardWeights(
        quality=payload.quality, stability=payload.stability,
        cost=payload.cost, latency=payload.latency,
    )


@router.get(
    "/model-governance/{call_point_id}/stats",
    response_model=list[ModelStatsResponse],
)
def get_stats(
    call_point_id: str, container: Container = Depends(get_container)
) -> list[ModelStatsResponse]:
    stats = container.model_governance_service.stats_for_call_point(call_point_id)
    return [_stats_response(s) for s in stats]


@router.get(
    "/model-governance/{call_point_id}/scorecards",
    response_model=list[ModelScorecardResponse],
)
def get_scorecards(
    call_point_id: str, container: Container = Depends(get_container)
) -> list[ModelScorecardResponse]:
    cards = container.model_governance_service.scorecards_for_call_point(call_point_id)
    return [
        ModelScorecardResponse(
            model_id=c.model_id, provider_id=c.stats.provider_id,
            quality_score=c.quality_score, comprehensive_score=c.comprehensive_score,
            stats=_stats_response(c.stats),
        )
        for c in cards
    ]


@router.get(
    "/model-governance/{call_point_id}/compare",
    response_model=list[ModelComparisonRowResponse],
)
def compare_models(
    call_point_id: str, sample_limit: int = 3, container: Container = Depends(get_container)
) -> list[ModelComparisonRowResponse]:
    rows = container.model_governance_service.compare_models(call_point_id, sample_limit)
    return [
        ModelComparisonRowResponse(
            model_id=r.model_id, provider_id=r.provider_id,
            sample_outputs=list(r.sample_outputs), stats=_stats_response(r.stats),
        )
        for r in rows
    ]


@router.post(
    "/model-governance/{call_point_id}/select-default",
    response_model=ModelScorecardResponse,
)
def select_default_model(
    call_point_id: str,
    payload: SelectDefaultModelRequest,
    container: Container = Depends(get_container),
) -> ModelScorecardResponse:
    policy = ModelSelectionPolicy(
        cost_budget=payload.cost_budget,
        latency_budget_ms=payload.latency_budget_ms,
        min_success_rate=payload.min_success_rate,
        min_quality_score=payload.min_quality_score,
    )
    card = container.model_governance_service.select_default_model(
        call_point_id, policy, quality_scores=payload.quality_scores,
        weights=_weights(payload.weights),
    )
    if card is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="no model satisfies the selection policy",
        )
    return ModelScorecardResponse(
        model_id=card.model_id, provider_id=card.stats.provider_id,
        quality_score=card.quality_score, comprehensive_score=card.comprehensive_score,
        stats=_stats_response(card.stats),
    )


def _golden_case_response(case: GoldenCase) -> GoldenCaseResponse:
    return GoldenCaseResponse(
        case_id=case.id, call_point_id=case.call_point_id, name=case.name,
        input_payload=case.input_payload, baseline_output=case.baseline_output,
        tags=list(case.tags),
    )


@router.post(
    "/golden-cases", response_model=GoldenCaseResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_golden_case(
    payload: CreateGoldenCaseRequest, container: Container = Depends(get_container)
) -> GoldenCaseResponse:
    case = GoldenCase.create(
        call_point_id=payload.call_point_id, name=payload.name,
        input_payload=payload.input_payload, baseline_output=payload.baseline_output,
        tags=payload.tags,
    )
    container.golden_cases[case.id] = case
    return _golden_case_response(case)


@router.post("/golden-cases/replay", response_model=list[ReplayResultResponse])
def replay_golden_cases(
    payload: ReplayGoldenCasesRequest, container: Container = Depends(get_container)
) -> list[ReplayResultResponse]:
    call_point = container.model_call_points.get(payload.call_point_id)
    if call_point is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="model call point not found"
        )
    cases = [
        c for c in container.golden_cases.values()
        if c.call_point_id == payload.call_point_id
    ]
    mode = ReplayMode(payload.mode)
    try:
        results = container.golden_case_replay_service.replay_all(
            cases, mode, call_point, model_id=payload.model_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return [
        ReplayResultResponse(
            case_id=r.case_id, call_point_id=r.call_point_id, mode=str(r.mode),
            model_invoked=r.model_invoked, output=r.output,
            baseline_output=r.baseline_output, invocation_id=r.invocation_id,
            matches_baseline=r.matches_baseline,
        )
        for r in results
    ]


@router.post("/prompt-ab-tests", response_model=ABTestReportResponse)
def run_prompt_ab_test(
    payload: ABTestRequest, container: Container = Depends(get_container)
) -> ABTestReportResponse:
    call_point = container.model_call_points.get(payload.call_point_id)
    if call_point is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="model call point not found"
        )
    try:
        variant_a = PromptTemplate.create(
            template_id=payload.variant_a.template_id, version=payload.variant_a.version,
            body=payload.variant_a.body,
        )
        variant_b = PromptTemplate.create(
            template_id=payload.variant_b.template_id, version=payload.variant_b.version,
            body=payload.variant_b.body,
        )
        report = container.ab_test_service.run(
            call_point, payload.model_id, variant_a, variant_b, payload.inputs
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    def _variant(v) -> VariantOutcomeResponse:
        return VariantOutcomeResponse(
            template_id=v.template_id, version=v.version, total=v.total,
            success=v.success, success_rate=v.success_rate,
            avg_latency_ms=v.avg_latency_ms, avg_cost=v.avg_cost,
        )

    return ABTestReportResponse(
        variant_a=_variant(report.variant_a),
        variant_b=_variant(report.variant_b),
        winner_template_id=report.winner_template_id,
        winner_version=report.winner_version,
    )
