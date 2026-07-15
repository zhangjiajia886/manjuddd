"""Agent 变更集上下文（ChangeSet Context）领域模型（§24 / §30）。

Agent 不直接修改领域对象，只输出结构化的 ProposedChangeSet，经 ContractValidator 校验、
（必要时）人工审批后，由 Domain Service 应用到目标聚合。本模块表达：

- ChangeOperationType：变更操作类型（add_scene / add_shot / update_shot_prompt /
  attach_artifact / update_character_profile / update_visual_bible / lock_artifact /
  mark_for_rerun）。
- ChangeOperation：单条变更操作值对象（操作类型 + 载荷）。
- ChangeSetStatus：变更集审批/应用状态机（pending → approved/rejected；approved → applied）。
- ProposedChangeSet：变更集聚合根，按操作类型与载荷自动判定是否高风险（高风险必须审批），
  维护审批与应用状态机，保证「未审批的高风险变更不得应用」「已应用不可重复应用」。

本模块只表达领域概念与不变量，不依赖框架、ORM 或模型 SDK。
"""
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4


class ChangeOperationType(StrEnum):
    """变更操作类型（对应 §30.4）。"""

    ADD_SCENE = "add_scene"
    ADD_SHOT = "add_shot"
    UPDATE_SHOT_PROMPT = "update_shot_prompt"
    ATTACH_ARTIFACT = "attach_artifact"
    UPDATE_CHARACTER_PROFILE = "update_character_profile"
    UPDATE_VISUAL_BIBLE = "update_visual_bible"
    LOCK_ARTIFACT = "lock_artifact"
    MARK_FOR_RERUN = "mark_for_rerun"


class ChangeSetStatus(StrEnum):
    """变更集审批/应用状态。"""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    APPLIED = "applied"


# 天然高风险的操作类型（§30.5）：改角色视觉身份、替换/锁定已锁产物等。
_HIGH_RISK_OPERATIONS = frozenset(
    {
        ChangeOperationType.UPDATE_CHARACTER_PROFILE,
        ChangeOperationType.UPDATE_VISUAL_BIBLE,
        ChangeOperationType.LOCK_ARTIFACT,
    }
)

# 替换已锁定产物视为高风险（attach_artifact 命中已锁定目标时）。
_REPLACE_LOCKED_KEY = "replaces_locked"
# 删除或重排大量 Shot 的阈值（mark_for_rerun / 重排操作 affected_count 超过即高风险）。
_BULK_SHOT_THRESHOLD = 5


@dataclass(frozen=True)
class ChangeOperation:
    """单条变更操作值对象。"""

    op_type: ChangeOperationType
    payload: dict[str, object] = field(default_factory=dict)

    def is_high_risk(self) -> bool:
        """该操作是否高风险。

        - 操作类型本身高风险（改角色设定/视觉圣经/锁定产物）。
        - attach_artifact 替换了已锁定产物。
        - 影响 Shot 数量超过批量阈值（删除/重排大量 Shot）。
        - 触及成片版本或平台导出规格。
        """
        if self.op_type in _HIGH_RISK_OPERATIONS:
            return True
        if self.op_type == ChangeOperationType.ATTACH_ARTIFACT and bool(
            self.payload.get(_REPLACE_LOCKED_KEY, False)
        ):
            return True
        affected = self.payload.get("affected_count", 0)
        if isinstance(affected, int) and affected > _BULK_SHOT_THRESHOLD:
            return True
        if self.payload.get("affects_final_video") or self.payload.get("affects_export_spec"):
            return True
        return False


@dataclass
class ProposedChangeSet:
    """Agent 提议变更集聚合根（§30.3）。

    维护审批与应用状态机；按操作集合自动判定 requires_approval（高风险必须审批）。
    """

    id: str
    target_aggregate_type: str
    target_aggregate_id: str
    operations: list[ChangeOperation]
    reason: str = ""
    generated_by_agent_policy: str = ""
    source_stage_run_id: str | None = None
    status: ChangeSetStatus = ChangeSetStatus.PENDING
    reviewer_id: str | None = None
    review_comment: str = ""

    def __post_init__(self) -> None:
        if not self.target_aggregate_type or not self.target_aggregate_id:
            raise ValueError("ProposedChangeSet requires target aggregate type and id")
        if not self.operations:
            raise ValueError("ProposedChangeSet must contain at least one operation")

    @classmethod
    def propose(
        cls,
        target_aggregate_type: str,
        target_aggregate_id: str,
        operations: list[ChangeOperation],
        reason: str = "",
        generated_by_agent_policy: str = "",
        source_stage_run_id: str | None = None,
    ) -> "ProposedChangeSet":
        return cls(
            id=str(uuid4()),
            target_aggregate_type=target_aggregate_type,
            target_aggregate_id=target_aggregate_id,
            operations=list(operations),
            reason=reason,
            generated_by_agent_policy=generated_by_agent_policy,
            source_stage_run_id=source_stage_run_id,
        )

    @property
    def requires_approval(self) -> bool:
        """是否需要人工审批：任一操作高风险即需审批。"""
        return any(op.is_high_risk() for op in self.operations)

    def approve(self, reviewer_id: str, comment: str = "") -> None:
        """审批通过：仅 pending 可审批。"""
        if self.status != ChangeSetStatus.PENDING:
            raise ValueError("Only pending change set can be approved")
        if not reviewer_id:
            raise ValueError("reviewer_id is required to approve")
        self.status = ChangeSetStatus.APPROVED
        self.reviewer_id = reviewer_id
        self.review_comment = comment

    def reject(self, reviewer_id: str, comment: str = "") -> None:
        """审批驳回：仅 pending 可驳回。"""
        if self.status != ChangeSetStatus.PENDING:
            raise ValueError("Only pending change set can be rejected")
        if not reviewer_id:
            raise ValueError("reviewer_id is required to reject")
        self.status = ChangeSetStatus.REJECTED
        self.reviewer_id = reviewer_id
        self.review_comment = comment

    def ensure_applicable(self) -> None:
        """断言可应用：

        - 已驳回/已应用不可再应用。
        - 高风险变更必须先审批通过（pending 高风险不得直接应用）。
        - 低风险变更允许从 pending 直接应用。
        """
        if self.status == ChangeSetStatus.APPLIED:
            raise ValueError("change set already applied")
        if self.status == ChangeSetStatus.REJECTED:
            raise ValueError("rejected change set cannot be applied")
        if self.requires_approval and self.status != ChangeSetStatus.APPROVED:
            raise ValueError("high-risk change set must be approved before applying")

    def mark_applied(self) -> None:
        """标记已应用（由 Domain Service 在成功应用后调用）。"""
        self.ensure_applicable()
        self.status = ChangeSetStatus.APPLIED
