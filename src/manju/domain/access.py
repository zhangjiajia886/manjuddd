"""访问控制上下文（Access Control Context）领域模型（§20 P2）。

承载基于角色的权限治理（RBAC）核心概念：
- Role：用户角色枚举（Creator / Director / Reviewer / Operator / Admin）。
- Permission：细粒度权限枚举（读知识、写知识、审批、锁定、运行工作流、管理用户等）。
- User：用户实体，持有一组角色；角色到权限的映射由 ROLE_PERMISSIONS 固化。
- 授权判定：User.has_permission / ensure_permission，Admin 拥有全部权限。

本模块只表达领域概念与不变量，不依赖框架、ORM 或鉴权中间件。
"""
from dataclasses import dataclass
from enum import StrEnum
from uuid import uuid4


class Role(StrEnum):
    """用户角色。"""

    CREATOR = "creator"
    DIRECTOR = "director"
    REVIEWER = "reviewer"
    OPERATOR = "operator"
    ADMIN = "admin"


class Permission(StrEnum):
    """细粒度权限。"""

    READ_KNOWLEDGE = "read_knowledge"
    WRITE_KNOWLEDGE = "write_knowledge"
    READ_PRIVATE_KNOWLEDGE = "read_private_knowledge"
    APPROVE = "approve"
    LOCK_ARTIFACT = "lock_artifact"
    RUN_WORKFLOW = "run_workflow"
    PUBLISH = "publish"
    MANAGE_USERS = "manage_users"


# 角色到权限的固化映射。Admin 在 has_permission 中短路为全权，无需逐项列举。
ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.CREATOR: frozenset(
        {
            Permission.READ_KNOWLEDGE,
            Permission.WRITE_KNOWLEDGE,
            Permission.RUN_WORKFLOW,
        }
    ),
    Role.DIRECTOR: frozenset(
        {
            Permission.READ_KNOWLEDGE,
            Permission.READ_PRIVATE_KNOWLEDGE,
            Permission.WRITE_KNOWLEDGE,
            Permission.RUN_WORKFLOW,
            Permission.LOCK_ARTIFACT,
        }
    ),
    Role.REVIEWER: frozenset(
        {
            Permission.READ_KNOWLEDGE,
            Permission.READ_PRIVATE_KNOWLEDGE,
            Permission.APPROVE,
        }
    ),
    Role.OPERATOR: frozenset(
        {
            Permission.READ_KNOWLEDGE,
            Permission.RUN_WORKFLOW,
            Permission.PUBLISH,
        }
    ),
    Role.ADMIN: frozenset(Permission),  # 全部权限
}


@dataclass
class User:
    """用户实体：持有一组角色，授权由角色映射推导。"""

    id: str
    name: str
    roles: frozenset[Role]

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("User.name is required")
        if not self.roles:
            raise ValueError("User must have at least one role")

    @classmethod
    def create(cls, name: str, roles: frozenset[Role] | set[Role] | list[Role]) -> "User":
        return cls(id=str(uuid4()), name=name, roles=frozenset(roles))

    @property
    def is_admin(self) -> bool:
        return Role.ADMIN in self.roles

    def permissions(self) -> frozenset[Permission]:
        """聚合所有角色的权限并集。"""
        if self.is_admin:
            return frozenset(Permission)
        acc: set[Permission] = set()
        for role in self.roles:
            acc |= ROLE_PERMISSIONS.get(role, frozenset())
        return frozenset(acc)

    def has_permission(self, permission: Permission) -> bool:
        """是否拥有某权限（Admin 恒为真）。"""
        if self.is_admin:
            return True
        return permission in self.permissions()

    def ensure_permission(self, permission: Permission) -> None:
        """断言拥有某权限，否则抛出 PermissionError。"""
        if not self.has_permission(permission):
            raise PermissionError(f"user {self.id} lacks permission {permission}")
