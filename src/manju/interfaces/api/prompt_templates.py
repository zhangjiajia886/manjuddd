"""提示词模板管理端点（漫剧各阶段扩写模板：入库 + 可修改）。

GET  /prompt-templates                  列出全部模板（各 template_id 取最新版）。
GET  /prompt-templates/{template_id}     取某模板最新版详情。
PUT  /prompt-templates/{template_id}     修改模板：以最新版为基线产出 version+1 新版落库。

模板由启动 seed 幂等入库（首版 v1）；此处的修改绝不覆盖历史版本，而是追加新版，
使「当前版 = max(version)」始终指向最近一次编辑，历史版本仍可回溯与 A/B。
"""
from fastapi import APIRouter, Depends, HTTPException, status

from manju.domain.prompt_template import PromptTemplate
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    PromptTemplateResponse,
    UpdatePromptTemplateRequest,
)

router = APIRouter(tags=["prompt-templates"])


def _present(template: PromptTemplate) -> PromptTemplateResponse:
    return PromptTemplateResponse(
        id=template.id,
        template_id=template.template_id,
        version=template.version,
        kind=str(template.kind),
        body=template.body,
        variables=list(template.variables),
        style_preset=template.style_preset,
        positive_prefix=template.positive_prefix,
        negative_preset=template.negative_preset,
        enabled=template.enabled,
    )


def _latest_by_template(container: Container) -> list[PromptTemplate]:
    """取每个 template_id 的最新版（list_all 含全部版本，此处按 template_id 去重取 max）。"""
    latest: dict[str, PromptTemplate] = {}
    for tpl in container.uow.prompt_templates.list_all():
        current = latest.get(tpl.template_id)
        if current is None or tpl.version > current.version:
            latest[tpl.template_id] = tpl
    return sorted(latest.values(), key=lambda t: t.template_id)


@router.get("/prompt-templates", response_model=list[PromptTemplateResponse])
def list_prompt_templates(
    container: Container = Depends(get_container),
) -> list[PromptTemplateResponse]:
    return [_present(tpl) for tpl in _latest_by_template(container)]


@router.get("/prompt-templates/{template_id}", response_model=PromptTemplateResponse)
def get_prompt_template(
    template_id: str, container: Container = Depends(get_container)
) -> PromptTemplateResponse:
    template = container.uow.prompt_templates.get(template_id)
    if template is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="prompt template not found"
        )
    return _present(template)


@router.put("/prompt-templates/{template_id}", response_model=PromptTemplateResponse)
def update_prompt_template(
    template_id: str,
    payload: UpdatePromptTemplateRequest,
    container: Container = Depends(get_container),
) -> PromptTemplateResponse:
    """以最新版为基线产出 version+1 新版并落库；仅提交需变更的字段。"""
    base = container.uow.prompt_templates.get(template_id)
    if base is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="prompt template not found"
        )
    try:
        new_version = PromptTemplate.create(
            template_id=base.template_id,
            version=base.version + 1,
            body=payload.body if payload.body is not None else base.body,
            kind=base.kind,
            style_preset=(
                payload.style_preset
                if payload.style_preset is not None
                else base.style_preset
            ),
            positive_prefix=(
                payload.positive_prefix
                if payload.positive_prefix is not None
                else base.positive_prefix
            ),
            negative_preset=(
                payload.negative_preset
                if payload.negative_preset is not None
                else base.negative_preset
            ),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if payload.enabled is not None:
        new_version.enabled = payload.enabled

    container.uow.prompt_templates.add(new_version)
    commit = getattr(container.uow, "commit", None)
    if callable(commit) and hasattr(container.uow, "session_registry"):
        container.uow.commit()
    return _present(new_version)
