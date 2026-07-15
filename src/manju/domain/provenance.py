"""版权与敏感性来源治理上下文（Provenance Context）领域模型（§20 P2）。

承载知识来源的可见性、版权与敏感性治理元数据，并固化生产准入不变量：
- Visibility：知识来源可见性（public / internal / private）。
- LicenseType：授权类型（原创 / 已授权商用 / 仅参考-禁商用 / 未知）。
- AllowedUsage：允许用途（生产 / 仅参考）。
- RedactionStatus：脱敏处理状态（不需要 / 待处理 / 已脱敏）。
- SensitiveLevel：敏感级别（公开 / 受限 / 机密）。
- ProvenanceMetadata：把上述维度聚合为一份来源治理元数据值对象，并提供：
  - can_enter_production：是否可进入生产 Workflow（禁商用 / 仅参考 / 未脱敏的敏感资料不得进入）。
  - is_readable_by：在给定用户权限下是否可读（private 需 READ_PRIVATE_KNOWLEDGE）。

本模块只表达领域概念与不变量，不依赖框架、ORM 或鉴权中间件。
"""
from dataclasses import dataclass
from enum import StrEnum

from manju.domain.access import Permission, User


class Visibility(StrEnum):
    """知识来源可见性。"""

    PUBLIC = "public"
    INTERNAL = "internal"
    PRIVATE = "private"


class LicenseType(StrEnum):
    """授权类型。"""

    ORIGINAL = "original"
    LICENSED_COMMERCIAL = "licensed_commercial"
    REFERENCE_ONLY = "reference_only"
    UNKNOWN = "unknown"


class AllowedUsage(StrEnum):
    """允许用途。"""

    PRODUCTION = "production"
    REFERENCE_ONLY = "reference_only"


class RedactionStatus(StrEnum):
    """脱敏处理状态。"""

    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    REDACTED = "redacted"


class SensitiveLevel(StrEnum):
    """敏感级别。"""

    PUBLIC = "public"
    RESTRICTED = "restricted"
    CONFIDENTIAL = "confidential"


# 可进入生产的授权类型：原创与已授权商用。
_PRODUCTION_LICENSES = frozenset({LicenseType.ORIGINAL, LicenseType.LICENSED_COMMERCIAL})


@dataclass(frozen=True)
class ProvenanceMetadata:
    """来源治理元数据值对象：可见性 + 版权 + 用途 + 脱敏 + 敏感级别。"""

    visibility: Visibility = Visibility.INTERNAL
    license_type: LicenseType = LicenseType.UNKNOWN
    copyright_owner: str = ""
    allowed_usage: AllowedUsage = AllowedUsage.REFERENCE_ONLY
    redaction_status: RedactionStatus = RedactionStatus.NOT_REQUIRED
    sensitive_level: SensitiveLevel = SensitiveLevel.PUBLIC

    def can_enter_production(self) -> bool:
        """是否可进入生产 Workflow。

        生产准入不变量（全部满足才放行）：
        - 用途必须允许生产（仅参考资料不得进入生产）。
        - 授权类型必须是原创或已授权商用（禁商用 / 未知授权不得进入）。
        - 敏感资料（受限 / 机密）必须已完成脱敏。
        """
        if self.allowed_usage != AllowedUsage.PRODUCTION:
            return False
        if self.license_type not in _PRODUCTION_LICENSES:
            return False
        if (
            self.sensitive_level != SensitiveLevel.PUBLIC
            and self.redaction_status != RedactionStatus.REDACTED
        ):
            return False
        return True

    def ensure_can_enter_production(self) -> None:
        """断言可进入生产，否则抛出 ValueError 说明原因。"""
        if self.allowed_usage != AllowedUsage.PRODUCTION:
            raise ValueError("reference-only material cannot enter production")
        if self.license_type not in _PRODUCTION_LICENSES:
            raise ValueError("non-commercial or unknown license cannot enter production")
        if (
            self.sensitive_level != SensitiveLevel.PUBLIC
            and self.redaction_status != RedactionStatus.REDACTED
        ):
            raise ValueError("sensitive material must be redacted before production")

    def is_readable_by(self, user: User) -> bool:
        """在给定用户权限下是否可读。

        - public / internal：拥有 READ_KNOWLEDGE 即可读。
        - private：额外要求 READ_PRIVATE_KNOWLEDGE。
        """
        if not user.has_permission(Permission.READ_KNOWLEDGE):
            return False
        if self.visibility == Visibility.PRIVATE:
            return user.has_permission(Permission.READ_PRIVATE_KNOWLEDGE)
        return True
