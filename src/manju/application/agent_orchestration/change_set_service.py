"""ChangeSetService——Agent 变更集的校验、审批与应用编排（§24 / §30）。

Agent 只产出 ProposedChangeSet，本服务把「校验 → 审批 → 应用到领域」串成用例：
- submit：用 ContractValidator 校验每条操作载荷，校验失败拒绝收单。
- approve / reject：人工审批高风险变更。
- apply：断言可应用（高风险须先审批通过）后，逐条交给已注册的 ChangeApplier 应用到目标聚合，
  成功后标记 applied。Agent 永远不直接写领域对象。
"""
from collections.abc import Callable
from typing import Protocol

from manju.application.contract_validator import ContractValidator
from manju.domain.change_set import (
    ChangeOperation,
    ChangeOperationType,
    ProposedChangeSet,
)


class ChangeApplier(Protocol):
    """变更应用 Port：把单条操作落到目标聚合（由领域服务实现）。"""

    def apply(self, change_set: ProposedChangeSet, operation: ChangeOperation) -> None:
        ...


class ChangeSetValidationError(ValueError):
    """变更集契约校验失败。"""


class ChangeSetService:
    """变更集校验/审批/应用编排服务。"""

    def __init__(
        self,
        applier: ChangeApplier,
        validators: dict[ChangeOperationType, ContractValidator] | None = None,
    ) -> None:
        self._applier = applier
        self._validators = validators or {}

    def submit(self, change_set: ProposedChangeSet) -> ProposedChangeSet:
        """收单前用 ContractValidator 校验每条操作载荷。"""
        errors: list[str] = []
        for op in change_set.operations:
            validator = self._validators.get(op.op_type)
            if validator is None:
                continue
            result = validator.validate_input(dict(op.payload))
            if not result.valid:
                errors.extend(f"{op.op_type}: {e}" for e in result.errors)
        if errors:
            raise ChangeSetValidationError("; ".join(errors))
        return change_set

    def apply(self, change_set: ProposedChangeSet) -> ProposedChangeSet:
        """应用变更集：高风险须先审批通过，否则拒绝。逐条应用后标记 applied。"""
        change_set.ensure_applicable()
        for op in change_set.operations:
            self._applier.apply(change_set, op)
        change_set.mark_applied()
        return change_set


class RecordingChangeApplier:
    """记录式 ChangeApplier：把应用过的操作记录下来，供本地与测试验证。"""

    def __init__(self, on_apply: Callable[[ProposedChangeSet, ChangeOperation], None] | None = None) -> None:
        self.applied: list[tuple[str, ChangeOperationType]] = []
        self._on_apply = on_apply

    def apply(self, change_set: ProposedChangeSet, operation: ChangeOperation) -> None:
        if self._on_apply is not None:
            self._on_apply(change_set, operation)
        self.applied.append((change_set.target_aggregate_id, operation.op_type))
