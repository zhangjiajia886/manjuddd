"""权限、版权、审计 HTTP 端点（§20 P2）。

- POST /users：创建用户（角色集合）。
- POST /access/read-knowledge：校验对知识来源的读权限（未授权读 private 返回 403 并留审计）。
- POST /access/admit-production：校验知识来源生产准入（禁商用/仅参考/未脱敏敏感返回 409 并留审计）。
- POST /access/approve、/access/lock：审批与锁定治理操作（成功留审计，无权 403）。
- GET /audit-logs：查询审计日志（可按 target 过滤）。
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status

from manju.application.access.access_governance_service import (
    AccessDeniedError,
    ProductionAdmissionError,
)
from manju.domain.access import Role, User
from manju.domain.provenance import (
    AllowedUsage,
    LicenseType,
    ProvenanceMetadata,
    RedactionStatus,
    SensitiveLevel,
    Visibility,
)
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import (
    AdmitProductionRequest,
    AuditLogResponse,
    CreateUserRequest,
    GovernedActionRequest,
    ProvenanceInput,
    ReadKnowledgeRequest,
    UserResponse,
)

router = APIRouter(tags=["access"])


def _to_provenance(payload: ProvenanceInput) -> ProvenanceMetadata:
    return ProvenanceMetadata(
        visibility=Visibility(payload.visibility),
        license_type=LicenseType(payload.license_type),
        copyright_owner=payload.copyright_owner,
        allowed_usage=AllowedUsage(payload.allowed_usage),
        redaction_status=RedactionStatus(payload.redaction_status),
        sensitive_level=SensitiveLevel(payload.sensitive_level),
    )


def _require_user(container: Container, user_id: str) -> User:
    user = container.users.get(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="user not found")
    return user


def _present_user(user: User) -> UserResponse:
    return UserResponse(
        id=user.id, name=user.name,
        roles=sorted(r.value for r in user.roles),
        permissions=sorted(p.value for p in user.permissions()),
    )


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: CreateUserRequest, container: Container = Depends(get_container)
) -> UserResponse:
    try:
        roles = {Role(r) for r in payload.roles}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"invalid role: {exc}") from exc
    user = User.create(name=payload.name, roles=roles)
    container.users[user.id] = user
    return _present_user(user)


@router.post("/access/read-knowledge", status_code=status.HTTP_204_NO_CONTENT)
def read_knowledge(
    payload: ReadKnowledgeRequest, container: Container = Depends(get_container)
) -> None:
    user = _require_user(container, payload.user_id)
    try:
        container.access_governance_service.read_knowledge(
            user, source_id=payload.source_id, provenance=_to_provenance(payload.provenance)
        )
    except AccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc


@router.post("/access/admit-production", status_code=status.HTTP_204_NO_CONTENT)
def admit_production(
    payload: AdmitProductionRequest, container: Container = Depends(get_container)
) -> None:
    user = _require_user(container, payload.user_id)
    try:
        container.access_governance_service.admit_to_production(
            user, source_id=payload.source_id, provenance=_to_provenance(payload.provenance)
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ProductionAdmissionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/access/approve", response_model=AuditLogResponse)
def approve(
    payload: GovernedActionRequest, container: Container = Depends(get_container)
) -> AuditLogResponse:
    user = _require_user(container, payload.user_id)
    try:
        log = container.access_governance_service.approve(
            user, target_type=payload.target_type,
            target_id=payload.target_id, comment=payload.comment,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return _present_audit(log)


@router.post("/access/lock", response_model=AuditLogResponse)
def lock_artifact(
    payload: GovernedActionRequest, container: Container = Depends(get_container)
) -> AuditLogResponse:
    user = _require_user(container, payload.user_id)
    try:
        log = container.access_governance_service.lock_artifact(
            user, artifact_id=payload.target_id, comment=payload.comment
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return _present_audit(log)


@router.get("/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    target_type: str | None = Query(default=None),
    target_id: str | None = Query(default=None),
    container: Container = Depends(get_container),
) -> list[AuditLogResponse]:
    logs = container.audit_sink.list_all()
    if target_type is not None and target_id is not None:
        logs = container.audit_sink.for_target(target_type, target_id)
    return [_present_audit(log) for log in logs]


def _present_audit(log) -> AuditLogResponse:  # type: ignore[no-untyped-def]
    return AuditLogResponse(
        id=log.id, actor_id=log.actor_id, action=str(log.action),
        target_type=log.target_type, target_id=log.target_id,
        succeeded=log.succeeded, detail=log.detail,
    )
