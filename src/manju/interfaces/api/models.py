"""单模型单接口调试端点（§17.4）。

POST /models/probe  对指定 provider+model+modality 发起一次探测调用，固化请求/响应
快照与错误分类，产出并暂存 ModelProbeResult。探测属于调试，不计入生产调用记录。
"""
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException

from manju.application.configuration.model_test_service import ModelTestRunInput
from manju.domain.model_governance.values import Modality
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    GeneratePromptRequest,
    GeneratePromptResponse,
    ModelTestCatalogResponse,
    ModelTestCategoryResponse,
    ModelTestHistoryEntryResponse,
    ModelTestItemResponse,
    ModelTestParamField,
    ModelTestParamOption,
    ModelProbeResultResponse,
    ModelTestRunRequest,
    ModelTestRunResponse,
    ProbeModelRequest,
)

router = APIRouter(tags=["models"])


def _present_model_tests(container: Container) -> ModelTestCatalogResponse:
    grouped: dict[str, list[ModelTestItemResponse]] = defaultdict(list)
    labels: dict[str, str] = {}
    for item in container.model_test_service.list_items():
        labels[item.category] = item.category_label
        grouped[item.category].append(
            ModelTestItemResponse(
                id=item.id,
                category=item.category,
                provider_id=item.provider_id,
                provider_label=item.provider_label,
                model_label=item.model_label,
                model_id=item.model_id,
                supported=item.supported,
                configured=item.configured,
                ready=item.ready,
                missing_requirements=item.missing_requirements,
                notes=item.notes,
                supports_prompt=item.supports_prompt,
                supports_reference_image=item.supports_reference_image,
                default_prompt=item.default_prompt,
                param_schema=[
                    ModelTestParamField(
                        key=f.key,
                        label=f.label,
                        type=f.type,
                        default=f.default,
                        options=[
                            ModelTestParamOption(value=o.value, label=o.label)
                            for o in f.options
                        ],
                        min=f.min,
                        max=f.max,
                        help=f.help,
                    )
                    for f in item.param_schema
                ],
                prompt_presets=list(item.prompt_presets),
                model_options=[
                    ModelTestParamOption(value=o.value, label=o.label)
                    for o in item.model_options
                ],
            )
        )
    return ModelTestCatalogResponse(
        categories=[
            ModelTestCategoryResponse(
                category=category,
                label=labels.get(category, category),
                items=items,
            )
            for category, items in grouped.items()
        ]
    )


@router.get("/model-tests", response_model=ModelTestCatalogResponse)
def list_model_tests(
    container: Container = Depends(get_container),
) -> ModelTestCatalogResponse:
    return _present_model_tests(container)


@router.post("/model-tests/{item_id}/run", response_model=ModelTestRunResponse)
def run_model_test(
    item_id: str,
    payload: ModelTestRunRequest | None = None,
    container: Container = Depends(get_container),
) -> ModelTestRunResponse:
    payload = payload or ModelTestRunRequest()
    run_input = ModelTestRunInput(
        prompt=payload.prompt,
        reference_image_base64=payload.reference_image_base64,
        params=dict(payload.params),
        model_id=payload.model_id,
    )
    try:
        result = container.model_test_service.run(item_id, run_input)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - expose real provider failure in test center
        item = container.model_test_service.get_item(item_id)
        return ModelTestRunResponse(
            item_id=item.id,
            category=item.category,
            provider_id=item.provider_id,
            succeeded=False,
            latency_ms=None,
            summary="模型测试失败",
            response_snapshot={},
            error=str(exc),
        )
    return ModelTestRunResponse(
        item_id=result.item_id,
        category=result.category,
        provider_id=result.provider_id,
        succeeded=result.succeeded,
        latency_ms=result.latency_ms,
        summary=result.summary,
        response_snapshot=result.response_snapshot,
        error=result.error,
    )


@router.post("/model-tests/generate-prompt", response_model=GeneratePromptResponse)
def generate_prompt(
    payload: GeneratePromptRequest | None = None,
    container: Container = Depends(get_container),
) -> GeneratePromptResponse:
    """用已配置的文本大模型把简短意图扩写为多条提示词候选。

    未配置任何文本供应商 → 400；模型调用/解析失败 → 502（暴露真实原因）。
    """
    payload = payload or GeneratePromptRequest()
    try:
        generator = container.build_prompt_suggestion_generator(
            provider_id=payload.provider_id, model_id=payload.model_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        suggestions = generator.generate(
            intent=payload.intent, category=payload.category, count=payload.count
        )
    except Exception as exc:  # noqa: BLE001 - 暴露真实模型/解析失败
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return GeneratePromptResponse(suggestions=suggestions)


@router.get(
    "/model-tests/{item_id}/history",
    response_model=list[ModelTestHistoryEntryResponse],
)
def list_model_test_history(
    item_id: str,
    container: Container = Depends(get_container),
) -> list[ModelTestHistoryEntryResponse]:
    return [
        ModelTestHistoryEntryResponse(
            id=e.id,
            item_id=e.item_id,
            category=e.category,
            provider_id=e.provider_id,
            prompt=e.prompt,
            params=e.params,
            has_reference_image=e.has_reference_image,
            succeeded=e.succeeded,
            latency_ms=e.latency_ms,
            summary=e.summary,
            response_snapshot=e.response_snapshot,
            error=e.error,
            created_at=e.created_at,
        )
        for e in container.model_test_service.history(item_id)
    ]


@router.post("/models/probe", response_model=ModelProbeResultResponse)
def probe_model(
    payload: ProbeModelRequest, container: Container = Depends(get_container)
) -> ModelProbeResultResponse:
    try:
        modality = Modality(payload.modality)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"invalid modality: {payload.modality}") from exc

    probe = container.model_probe_service.probe(
        provider_id=payload.provider_id,
        model_id=payload.model_id,
        modality=modality,
        request_payload=payload.request_payload,
        timeout=payload.timeout,
    )
    container.probe_results[probe.id] = probe

    return ModelProbeResultResponse(
        probe_id=probe.id,
        provider_id=probe.provider_id,
        model_id=probe.model_id,
        modality=str(probe.modality),
        succeeded=probe.succeeded,
        latency_ms=probe.latency_ms,
        request_snapshot=probe.request_snapshot,
        response_snapshot=probe.response_snapshot,
        authentication_error=probe.authentication_error,
        schema_parse_error=probe.schema_parse_error,
        error=probe.error,
    )
