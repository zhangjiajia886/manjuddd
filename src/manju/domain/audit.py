"""审计上下文（Audit Context）领域模型（§20 P2）。

承载治理操作的审计留痕核心概念：
- AuditAction：被审计的操作类型（审批 / 驳回 / 锁定 / 发布 / 访问被拒 / 生产准入被拒等）。
- AuditLog：审计日志实体，记录「谁 在何时 对哪个对象 做了什么 结果如何」，不可变追溯。

本模块只表达领域概念与不变量，不依赖框架、ORM 或日志后端。
"""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class AuditAction(StrEnum):
    """被审计的治理操作类型。"""

    APPROVE = "approve"
    REJECT = "reject"
    LOCK = "lock"
    PUBLISH = "publish"
    ACCESS_DENIED = "access_denied"
    PRODUCTION_DENIED = "production_denied"


@dataclass(frozen=True)
class AuditLog:
    """审计日志实体：一条不可变的治理操作留痕。"""

    id: str
    actor_id: str
    action: AuditAction
    target_type: str
    target_id: str
    succeeded: bool = True
    detail: str = ""
    created_at: datetime | None = field(default=None)

    def __post_init__(self) -> None:
        if not self.actor_id:
            raise ValueError("AuditLog.actor_id is required")
        if not self.target_type or not self.target_id:
            raise ValueError("AuditLog.target_type and target_id are required")
        if self.created_at is None:
            object.__setattr__(self, "created_at", datetime.now(UTC))

    @classmethod
    def record(
        cls,
        actor_id: str,
        action: AuditAction,
        target_type: str,
        target_id: str,
        succeeded: bool = True,
        detail: str = "",
    ) -> "AuditLog":
        return cls(
            id=str(uuid4()),
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            succeeded=succeeded,
            detail=detail,
        )
