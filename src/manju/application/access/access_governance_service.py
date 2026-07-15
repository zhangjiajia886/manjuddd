"""AccessGovernanceService——访问控制、生产准入与审计留痕用例（§20 P2）。

把 RBAC（access）、来源治理（provenance）与审计（audit）三者编排为可被接口层调用的治理用例：
- read_knowledge：未授权用户读取 private 知识被拒，并留下 access_denied 审计。
- admit_to_production：禁商用 / 仅参考 / 未脱敏的敏感资料不得进入生产，被拒留下 production_denied 审计。
- approve / lock / publish：审批与锁定等治理操作成功后留下对应审计。

审计日志写入注入的 AuditLogSink（Protocol），默认内存实现 InMemoryAuditLogSink 供本地与测试。
"""
from typing import Protocol

from manju.domain.access import Permission, User
from manju.domain.audit import AuditAction, AuditLog
from manju.domain.provenance import ProvenanceMetadata


class AuditLogSink(Protocol):
    """审计日志落库 Port。"""

    def append(self, log: AuditLog) -> None:
        ...

    def list_all(self) -> list[AuditLog]:
        ...


class InMemoryAuditLogSink:
    """内存审计日志落库实现，供本地与测试使用。"""

    def __init__(self) -> None:
        self._logs: list[AuditLog] = []

    def append(self, log: AuditLog) -> None:
        self._logs.append(log)

    def list_all(self) -> list[AuditLog]:
        return list(self._logs)

    def for_target(self, target_type: str, target_id: str) -> list[AuditLog]:
        return [
            log for log in self._logs
            if log.target_type == target_type and log.target_id == target_id
        ]


class AccessDeniedError(PermissionError):
    """访问被拒：已留审计后抛出，供接口层映射为 403。"""


class ProductionAdmissionError(ValueError):
    """生产准入被拒：已留审计后抛出，供接口层映射为 409。"""


class AccessGovernanceService:
    """访问控制 + 生产准入 + 审计编排服务。"""

    def __init__(self, audit_sink: AuditLogSink) -> None:
        self._audit = audit_sink

    def read_knowledge(
        self,
        user: User,
        source_id: str,
        provenance: ProvenanceMetadata,
    ) -> None:
        """校验用户对知识来源的读权限；被拒时留审计并抛 AccessDeniedError。"""
        if not provenance.is_readable_by(user):
            self._audit.append(
                AuditLog.record(
                    actor_id=user.id, action=AuditAction.ACCESS_DENIED,
                    target_type="knowledge_source", target_id=source_id,
                    succeeded=False,
                    detail=f"visibility={provenance.visibility}",
                )
            )
            raise AccessDeniedError(
                f"user {user.id} cannot read {provenance.visibility} knowledge {source_id}"
            )

    def admit_to_production(
        self,
        user: User,
        source_id: str,
        provenance: ProvenanceMetadata,
    ) -> None:
        """校验知识来源是否可进入生产 Workflow；被拒时留审计并抛 ProductionAdmissionError。"""
        user.ensure_permission(Permission.RUN_WORKFLOW)
        try:
            provenance.ensure_can_enter_production()
        except ValueError as exc:
            self._audit.append(
                AuditLog.record(
                    actor_id=user.id, action=AuditAction.PRODUCTION_DENIED,
                    target_type="knowledge_source", target_id=source_id,
                    succeeded=False, detail=str(exc),
                )
            )
            raise ProductionAdmissionError(str(exc)) from exc

    def approve(self, user: User, target_type: str, target_id: str, comment: str = "") -> AuditLog:
        """审批操作：要求 APPROVE 权限，成功后留审计。"""
        return self._governed_action(
            user, Permission.APPROVE, AuditAction.APPROVE, target_type, target_id, comment
        )

    def lock_artifact(self, user: User, artifact_id: str, comment: str = "") -> AuditLog:
        """锁定操作：要求 LOCK_ARTIFACT 权限，成功后留审计。"""
        return self._governed_action(
            user, Permission.LOCK_ARTIFACT, AuditAction.LOCK, "artifact", artifact_id, comment
        )

    def publish(self, user: User, package_id: str, comment: str = "") -> AuditLog:
        """发布操作：要求 PUBLISH 权限，成功后留审计。"""
        return self._governed_action(
            user, Permission.PUBLISH, AuditAction.PUBLISH, "publish_package", package_id, comment
        )

    def _governed_action(
        self,
        user: User,
        permission: Permission,
        action: AuditAction,
        target_type: str,
        target_id: str,
        comment: str,
    ) -> AuditLog:
        try:
            user.ensure_permission(permission)
        except PermissionError:
            self._audit.append(
                AuditLog.record(
                    actor_id=user.id, action=AuditAction.ACCESS_DENIED,
                    target_type=target_type, target_id=target_id,
                    succeeded=False, detail=f"missing {permission}",
                )
            )
            raise
        log = AuditLog.record(
            actor_id=user.id, action=action, target_type=target_type,
            target_id=target_id, succeeded=True, detail=comment,
        )
        self._audit.append(log)
        return log
