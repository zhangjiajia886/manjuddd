"""模型治理相关 HTTP 端点：列出调用点、设置调用点默认绑定。

GET /model-call-points 返回所有调用点及其当前默认绑定。
PUT /model-bindings/{call_point_id} 把指定供应商+模型绑定为该调用点的默认。
绑定合法性由领域层 ModelBinding.create 强制校验（模态/能力/供应商可用性），
接口层只负责转译，违规返回 422。
"""
from fastapi import APIRouter, Depends, HTTPException, status

from manju.domain.model_governance.callpoint import ModelBinding, ModelCallPoint
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    ModelBindingResponse,
    ModelCallPointResponse,
    PutModelBindingRequest,
)

router = APIRouter(tags=["model-governance"])


def _present_binding(binding: ModelBinding) -> ModelBindingResponse:
    return ModelBindingResponse(
        binding_id=binding.id,
        call_point_id=binding.call_point_id,
        provider_id=binding.provider_id,
        model_id=binding.model_id,
        is_default=binding.is_default,
    )


def _present_call_point(
    call_point: ModelCallPoint, default_binding: ModelBinding | None
) -> ModelCallPointResponse:
    return ModelCallPointResponse(
        call_point_id=call_point.call_point_id,
        name=call_point.name,
        modality=str(call_point.modality),
        requires_structured_output=call_point.requires_structured_output,
        requires_reference_image=call_point.requires_reference_image,
        is_async_media=call_point.is_async_media,
        default_binding=_present_binding(default_binding) if default_binding else None,
    )


@router.get("/model-call-points", response_model=list[ModelCallPointResponse])
def list_model_call_points(
    container: Container = Depends(get_container),
) -> list[ModelCallPointResponse]:
    result: list[ModelCallPointResponse] = []
    for call_point in container.model_call_points.list_all():
        default = container.model_bindings.find_default_for_call_point(call_point.call_point_id)
        result.append(_present_call_point(call_point, default))
    return result


@router.put("/model-bindings/{call_point_id}", response_model=ModelBindingResponse)
def put_model_binding(
    call_point_id: str,
    payload: PutModelBindingRequest,
    container: Container = Depends(get_container),
) -> ModelBindingResponse:
    call_point = container.model_call_points.get(call_point_id)
    if call_point is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="model call point not found"
        )

    provider = container.model_providers.get(payload.provider_id)
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="provider not found")

    capability = container.model_capabilities.get_for_model(
        payload.provider_id, payload.model_id
    )
    if capability is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="capability not found")

    try:
        binding = ModelBinding.create(
            call_point, provider, capability, is_default=payload.is_default
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    container.model_bindings.add(binding)
    return _present_binding(binding)
