"""权限、版权、审计领域与治理服务测试（§20 P2）。

覆盖 §20 三个测试项：
1. 未授权用户不能读取 private KnowledgeSource。
2. 禁止商用资料不能进入生产 Workflow。
3. 审批与锁定操作有审计记录。
"""
import pytest

from manju.application.access.access_governance_service import (
    AccessDeniedError,
    AccessGovernanceService,
    InMemoryAuditLogSink,
    ProductionAdmissionError,
)
from manju.domain.access import Permission, Role, User
from manju.domain.audit import AuditAction, AuditLog
from manju.domain.provenance import (
    AllowedUsage,
    LicenseType,
    ProvenanceMetadata,
    RedactionStatus,
    SensitiveLevel,
    Visibility,
)


def _creator() -> User:
    return User.create(name="阿创", roles={Role.CREATOR})


def _reviewer() -> User:
    return User.create(name="阿审", roles={Role.REVIEWER})


def _director() -> User:
    return User.create(name="阿导", roles={Role.DIRECTOR})


def _admin() -> User:
    return User.create(name="管理员", roles={Role.ADMIN})


# --- RBAC 角色与权限 --------------------------------------------------------

def test_role_permissions_mapping() -> None:
    assert _creator().has_permission(Permission.WRITE_KNOWLEDGE)
    assert not _creator().has_permission(Permission.APPROVE)
    assert _reviewer().has_permission(Permission.APPROVE)
    assert _director().has_permission(Permission.LOCK_ARTIFACT)


def test_admin_has_all_permissions() -> None:
    admin = _admin()
    for perm in Permission:
        assert admin.has_permission(perm)


def test_user_requires_role() -> None:
    with pytest.raises(ValueError, match="at least one role"):
        User.create(name="x", roles=set())


def test_ensure_permission_raises() -> None:
    with pytest.raises(PermissionError):
        _creator().ensure_permission(Permission.APPROVE)


# --- 测试项 1：未授权用户不能读取 private KnowledgeSource --------------------

def test_creator_cannot_read_private_knowledge() -> None:
    sink = InMemoryAuditLogSink()
    svc = AccessGovernanceService(sink)
    private = ProvenanceMetadata(visibility=Visibility.PRIVATE)
    with pytest.raises(AccessDeniedError):
        svc.read_knowledge(_creator(), source_id="ks-1", provenance=private)
    # 留下 access_denied 审计
    logs = sink.list_all()
    assert len(logs) == 1
    assert logs[0].action == AuditAction.ACCESS_DENIED
    assert logs[0].succeeded is False


def test_reviewer_can_read_private_knowledge() -> None:
    sink = InMemoryAuditLogSink()
    svc = AccessGovernanceService(sink)
    private = ProvenanceMetadata(visibility=Visibility.PRIVATE)
    svc.read_knowledge(_reviewer(), source_id="ks-1", provenance=private)  # 不抛
    assert sink.list_all() == []  # 成功读取无审计噪声


def test_public_knowledge_readable_by_creator() -> None:
    svc = AccessGovernanceService(InMemoryAuditLogSink())
    public = ProvenanceMetadata(visibility=Visibility.PUBLIC)
    svc.read_knowledge(_creator(), source_id="ks-1", provenance=public)


# --- 测试项 2：禁止商用资料不能进入生产 Workflow ----------------------------

def test_reference_only_cannot_enter_production() -> None:
    sink = InMemoryAuditLogSink()
    svc = AccessGovernanceService(sink)
    ref_only = ProvenanceMetadata(
        license_type=LicenseType.REFERENCE_ONLY,
        allowed_usage=AllowedUsage.REFERENCE_ONLY,
    )
    with pytest.raises(ProductionAdmissionError):
        svc.admit_to_production(_creator(), source_id="ks-9", provenance=ref_only)
    logs = sink.list_all()
    assert logs[0].action == AuditAction.PRODUCTION_DENIED


def test_unknown_license_cannot_enter_production() -> None:
    meta = ProvenanceMetadata(
        license_type=LicenseType.UNKNOWN,
        allowed_usage=AllowedUsage.PRODUCTION,
    )
    assert meta.can_enter_production() is False


def test_sensitive_unredacted_cannot_enter_production() -> None:
    meta = ProvenanceMetadata(
        license_type=LicenseType.LICENSED_COMMERCIAL,
        allowed_usage=AllowedUsage.PRODUCTION,
        sensitive_level=SensitiveLevel.CONFIDENTIAL,
        redaction_status=RedactionStatus.PENDING,
    )
    assert meta.can_enter_production() is False


def test_licensed_commercial_can_enter_production() -> None:
    svc = AccessGovernanceService(InMemoryAuditLogSink())
    meta = ProvenanceMetadata(
        license_type=LicenseType.LICENSED_COMMERCIAL,
        copyright_owner="某素材库",
        allowed_usage=AllowedUsage.PRODUCTION,
        sensitive_level=SensitiveLevel.RESTRICTED,
        redaction_status=RedactionStatus.REDACTED,
    )
    assert meta.can_enter_production() is True
    svc.admit_to_production(_creator(), source_id="ks-2", provenance=meta)  # 不抛


# --- 测试项 3：审批与锁定操作有审计记录 -------------------------------------

def test_approve_creates_audit_log() -> None:
    sink = InMemoryAuditLogSink()
    svc = AccessGovernanceService(sink)
    log = svc.approve(_reviewer(), target_type="storyboard", target_id="sb-1", comment="过审")
    assert log.action == AuditAction.APPROVE
    assert log.succeeded
    assert sink.for_target("storyboard", "sb-1")[0].detail == "过审"


def test_lock_creates_audit_log() -> None:
    sink = InMemoryAuditLogSink()
    svc = AccessGovernanceService(sink)
    log = svc.lock_artifact(_director(), artifact_id="art-1")
    assert log.action == AuditAction.LOCK
    assert sink.for_target("artifact", "art-1")


def test_unauthorized_approve_audited_and_blocked() -> None:
    sink = InMemoryAuditLogSink()
    svc = AccessGovernanceService(sink)
    with pytest.raises(PermissionError):
        svc.approve(_creator(), target_type="storyboard", target_id="sb-1")
    # 拒绝也留痕
    assert sink.list_all()[0].action == AuditAction.ACCESS_DENIED


def test_audit_log_requires_actor_and_target() -> None:
    with pytest.raises(ValueError):
        AuditLog.record(actor_id="", action=AuditAction.LOCK, target_type="artifact", target_id="a")
