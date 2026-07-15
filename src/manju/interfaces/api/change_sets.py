"""Agent 变更集 HTTP 端点（§24 / §30）。

Agent 不直接改领域对象，只提交 ProposedChangeSet，经此审批/应用：
- POST /change-sets：提交变更集（ContractValidator 校验失败返回 422）。
- POST /change-sets/{id}/approve、/reject：人工审批高风险变更。
- POST /change-sets/{id}/apply：应用变更集（高风险须先审批通过，否则 409）。
- GET /change-sets/{id}：查询变更集状态。
"""
from fastapi import APIRouter, Depends, HTTPException, status

from manju.application.agent_orchestration.change_set_service import (
    ChangeSetValidationError,
)
from manju.domain.change_set import (
    ChangeOperation,
    ChangeOperationType,
    ProposedChangeSet,
)
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    ChangeOperationInput,
    ChangeSetResponse,
    ProposeChangeSetRequest,
    ReviewChangeSetRequest,
)

router = APIRouter(tags=["change-sets"])


def _present(cs: ProposedChangeSet) -> ChangeSetResponse:
    return ChangeSetResponse(
        id=cs.id,
        target_aggregate_type=cs.target_aggregate_type,
        target_aggregate_id=cs.target_aggregate_id,
        operations=[
            ChangeOperationInput(op_type=str(op.op_type), payload=dict(op.payload))
            for op in cs.operations
        ],
        reason=cs.reason,
        requires_approval=cs.requires_approval,
        status=str(cs.status),
        reviewer_id=cs.reviewer_id,
        review_comment=cs.review_comment,
    )


def _require(container: Container, change_set_id: str) -> ProposedChangeSet:
    cs = container.change_sets.get(change_set_id)
    if cs is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="change set not found"
        )
    return cs


@router.post("/change-sets", response_model=ChangeSetResponse, status_code=status.HTTP_201_CREATED)
def propose_change_set(
    payload: ProposeChangeSetRequest, container: Container = Depends(get_container)
) -> ChangeSetResponse:
    operations = [
        ChangeOperation(op_type=ChangeOperationType(op.op_type), payload=dict(op.payload))
        for op in payload.operations
    ]
    cs = ProposedChangeSet.propose(
        target_aggregate_type=payload.target_aggregate_type,
        target_aggregate_id=payload.target_aggregate_id,
        operations=operations,
        reason=payload.reason,
        generated_by_agent_policy=payload.generated_by_agent_policy,
        source_stage_run_id=payload.source_stage_run_id,
    )
    try:
        container.change_set_service.submit(cs)
    except ChangeSetValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    container.change_sets[cs.id] = cs
    return _present(cs)


@router.post("/change-sets/{change_set_id}/approve", response_model=ChangeSetResponse)
def approve_change_set(
    change_set_id: str,
    payload: ReviewChangeSetRequest,
    container: Container = Depends(get_container),
) -> ChangeSetResponse:
    cs = _require(container, change_set_id)
    try:
        cs.approve(reviewer_id=payload.reviewer_id, comment=payload.comment)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _present(cs)


@router.post("/change-sets/{change_set_id}/reject", response_model=ChangeSetResponse)
def reject_change_set(
    change_set_id: str,
    payload: ReviewChangeSetRequest,
    container: Container = Depends(get_container),
) -> ChangeSetResponse:
    cs = _require(container, change_set_id)
    try:
        cs.reject(reviewer_id=payload.reviewer_id, comment=payload.comment)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _present(cs)


@router.post("/change-sets/{change_set_id}/apply", response_model=ChangeSetResponse)
def apply_change_set(
    change_set_id: str, container: Container = Depends(get_container)
) -> ChangeSetResponse:
    cs = _require(container, change_set_id)
    try:
        container.change_set_service.apply(cs)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _present(cs)


@router.get("/change-sets/{change_set_id}", response_model=ChangeSetResponse)
def get_change_set(
    change_set_id: str, container: Container = Depends(get_container)
) -> ChangeSetResponse:
    return _present(_require(container, change_set_id))
