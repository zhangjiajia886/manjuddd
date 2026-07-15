"""模型治理上下文的 SQLAlchemy 仓储。

负责在领域对象与 ORM 表之间转换，复杂字段以 JSON 序列化存储。
"""
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from manju.domain.model_governance.callpoint import (
    ModelBinding,
    ModelCallPoint,
    WorkflowModelBinding,
)
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.invocation import InvocationStatus, ModelInvocation
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.selection import ModelSelectionPolicy
from manju.domain.model_governance.values import (
    CallMode,
    HealthState,
    Modality,
    ModelHealthStatus,
    OutputType,
    ProviderStatus,
)
from manju.infrastructure.orm_models import (
    GovernanceModelInvocationORM,
    ModelBindingORM,
    ModelCallPointORM,
    ModelCapabilityORM,
    ModelProviderORM,
    WorkflowModelBindingORM,
)


def _upsert(session: Session, orm_cls, pk: str, orm) -> None:
    """根据主键上插：存在则逐字段更新，否则新增。"""
    existing = session.get(orm_cls, pk)
    if existing:
        for k, v in vars(orm).items():
            if not k.startswith("_"):
                setattr(existing, k, v)
    else:
        session.add(orm)


# ---------------------------------------------------------------------------
# ModelProvider
# ---------------------------------------------------------------------------

class SQLAlchemyModelProviderRepository:
    """ModelProvider 仓储：按 provider_id 存取供应商及其健康状态。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, provider: ModelProvider) -> None:
        orm = ModelProviderORM(
            id=provider.id, provider_id=provider.provider_id, name=provider.name,
            status=str(provider.status), health_state=str(provider.health.state),
            success_rate=provider.health.success_rate,
            avg_latency_ms=provider.health.avg_latency_ms,
            provider_policy_json=json.dumps(provider.provider_policy, ensure_ascii=False),
        )
        _upsert(self._session, ModelProviderORM, provider.id, orm)

    def get(self, provider_id: str) -> ModelProvider | None:
        row = self._session.execute(
            select(ModelProviderORM).where(ModelProviderORM.provider_id == provider_id)
        ).scalars().first()
        if not row:
            return None
        return ModelProvider(
            id=row.id, provider_id=row.provider_id, name=row.name,
            status=ProviderStatus(row.status),
            health=ModelHealthStatus(
                state=HealthState(row.health_state),
                success_rate=row.success_rate, avg_latency_ms=row.avg_latency_ms),
            provider_policy=json.loads(row.provider_policy_json),
        )


# ---------------------------------------------------------------------------
# ModelCapability
# ---------------------------------------------------------------------------

class SQLAlchemyModelCapabilityRepository:
    """ModelCapability 仓储：支持按 id 或（供应商, 模型）查询能力。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, capability: ModelCapability) -> None:
        orm = ModelCapabilityORM(
            id=capability.id, model_id=capability.model_id, provider_id=capability.provider_id,
            modality=str(capability.modality),
            supported_call_modes_json=json.dumps(sorted(str(m) for m in capability.supported_call_modes)),
            output_types_json=json.dumps(sorted(str(o) for o in capability.output_types)),
            supports_structured_output=capability.supports_structured_output,
            supports_reference_image=capability.supports_reference_image,
            supports_multi_image=capability.supports_multi_image,
            supports_seed=capability.supports_seed,
            max_input_tokens=capability.max_input_tokens,
            max_output_tokens=capability.max_output_tokens,
            default_timeout_ms=capability.default_timeout_ms,
        )
        _upsert(self._session, ModelCapabilityORM, capability.id, orm)

    def get(self, capability_id: str) -> ModelCapability | None:
        row = self._session.get(ModelCapabilityORM, capability_id)
        return self._from_orm(row) if row else None

    def get_for_model(self, provider_id: str, model_id: str) -> ModelCapability | None:
        row = self._session.execute(
            select(ModelCapabilityORM).where(
                ModelCapabilityORM.provider_id == provider_id,
                ModelCapabilityORM.model_id == model_id,
            )
        ).scalars().first()
        return self._from_orm(row) if row else None

    @staticmethod
    def _from_orm(row: ModelCapabilityORM) -> ModelCapability:
        return ModelCapability(
            id=row.id, model_id=row.model_id, provider_id=row.provider_id,
            modality=Modality(row.modality),
            supported_call_modes=frozenset(CallMode(m) for m in json.loads(row.supported_call_modes_json)),
            output_types=frozenset(OutputType(o) for o in json.loads(row.output_types_json)),
            supports_structured_output=row.supports_structured_output,
            supports_reference_image=row.supports_reference_image,
            supports_multi_image=row.supports_multi_image,
            supports_seed=row.supports_seed,
            max_input_tokens=row.max_input_tokens,
            max_output_tokens=row.max_output_tokens,
            default_timeout_ms=row.default_timeout_ms,
        )


# ---------------------------------------------------------------------------
# ModelCallPoint
# ---------------------------------------------------------------------------

class SQLAlchemyModelCallPointRepository:
    """ModelCallPoint 仓储：按 call_point_id 存取调用点及其选择策略。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, call_point: ModelCallPoint) -> None:
        policy = call_point.selection_policy
        orm = ModelCallPointORM(
            id=call_point.id, call_point_id=call_point.call_point_id, name=call_point.name,
            modality=str(call_point.modality),
            requires_structured_output=call_point.requires_structured_output,
            requires_reference_image=call_point.requires_reference_image,
            is_async_media=call_point.is_async_media,
            selection_policy_json=json.dumps({
                "cost_budget": policy.cost_budget,
                "latency_budget_ms": policy.latency_budget_ms,
                "min_success_rate": policy.min_success_rate,
                "min_quality_score": policy.min_quality_score,
            }),
        )
        _upsert(self._session, ModelCallPointORM, call_point.id, orm)

    def get(self, call_point_id: str) -> ModelCallPoint | None:
        row = self._session.execute(
            select(ModelCallPointORM).where(ModelCallPointORM.call_point_id == call_point_id)
        ).scalars().first()
        if not row:
            return None
        p = json.loads(row.selection_policy_json)
        return ModelCallPoint(
            id=row.id, call_point_id=row.call_point_id, name=row.name,
            modality=Modality(row.modality),
            requires_structured_output=row.requires_structured_output,
            requires_reference_image=row.requires_reference_image,
            is_async_media=row.is_async_media,
            selection_policy=ModelSelectionPolicy(
                cost_budget=p.get("cost_budget"),
                latency_budget_ms=p.get("latency_budget_ms"),
                min_success_rate=p.get("min_success_rate", 0.0),
                min_quality_score=p.get("min_quality_score", 0.0)),
        )


# ---------------------------------------------------------------------------
# ModelBinding / WorkflowModelBinding
# ---------------------------------------------------------------------------

class SQLAlchemyModelBindingRepository:
    """ModelBinding 仓储：存取生产绑定与工作流级绑定快照。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, binding: ModelBinding) -> None:
        orm = ModelBindingORM(
            id=binding.id, call_point_id=binding.call_point_id,
            provider_id=binding.provider_id, model_id=binding.model_id,
            is_default=binding.is_default,
            capability_snapshot_json=json.dumps(binding.capability_snapshot, ensure_ascii=False),
        )
        _upsert(self._session, ModelBindingORM, binding.id, orm)

    def get(self, binding_id: str) -> ModelBinding | None:
        row = self._session.get(ModelBindingORM, binding_id)
        if not row:
            return None
        return ModelBinding(
            id=row.id, call_point_id=row.call_point_id, provider_id=row.provider_id,
            model_id=row.model_id, is_default=row.is_default,
            capability_snapshot=json.loads(row.capability_snapshot_json),
        )

    def find_default_for_call_point(self, call_point_id: str) -> ModelBinding | None:
        """查询调用点的默认生产绑定；不存在则返回 None。"""
        row = self._session.execute(
            select(ModelBindingORM).where(
                ModelBindingORM.call_point_id == call_point_id,
                ModelBindingORM.is_default.is_(True),
            )
        ).scalars().first()
        if not row:
            return None
        return ModelBinding(
            id=row.id, call_point_id=row.call_point_id, provider_id=row.provider_id,
            model_id=row.model_id, is_default=row.is_default,
            capability_snapshot=json.loads(row.capability_snapshot_json),
        )

    def add_workflow_binding(self, binding: WorkflowModelBinding) -> None:
        orm = WorkflowModelBindingORM(
            id=binding.id, workflow_run_id=binding.workflow_run_id,
            call_point_id=binding.call_point_id,
            binding_snapshot_json=json.dumps(binding.binding_snapshot, ensure_ascii=False),
        )
        _upsert(self._session, WorkflowModelBindingORM, binding.id, orm)

    def list_workflow_bindings(self, workflow_run_id: str) -> list[WorkflowModelBinding]:
        rows = self._session.execute(
            select(WorkflowModelBindingORM).where(
                WorkflowModelBindingORM.workflow_run_id == workflow_run_id)
        ).scalars().all()
        return [
            WorkflowModelBinding(
                id=r.id, workflow_run_id=r.workflow_run_id, call_point_id=r.call_point_id,
                binding_snapshot=json.loads(r.binding_snapshot_json))
            for r in rows
        ]


# ---------------------------------------------------------------------------
# ModelInvocation
# ---------------------------------------------------------------------------

class SQLAlchemyGovernanceModelInvocationRepository:
    """ModelInvocation 仓储：记录与查询模型调用及其生命周期状态。"""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, invocation: ModelInvocation) -> None:
        orm = GovernanceModelInvocationORM(
            id=invocation.id, call_point_id=invocation.call_point_id,
            provider_id=invocation.provider_id, model_id=invocation.model_id,
            status=str(invocation.status),
            input_snapshot_json=json.dumps(invocation.input_snapshot, ensure_ascii=False),
            output_snapshot_json=json.dumps(invocation.output_snapshot, ensure_ascii=False)
            if invocation.output_snapshot is not None else None,
            latency_ms=invocation.latency_ms, cost=invocation.cost,
            error_message=invocation.error_message,
            stage_run_id=invocation.stage_run_id, step_run_id=invocation.step_run_id,
            created_at=invocation.created_at,
        )
        _upsert(self._session, GovernanceModelInvocationORM, invocation.id, orm)

    def get(self, invocation_id: str) -> ModelInvocation | None:
        row = self._session.get(GovernanceModelInvocationORM, invocation_id)
        if not row:
            return None
        return ModelInvocation(
            id=row.id, call_point_id=row.call_point_id, provider_id=row.provider_id,
            model_id=row.model_id, status=InvocationStatus(row.status),
            input_snapshot=json.loads(row.input_snapshot_json),
            output_snapshot=json.loads(row.output_snapshot_json) if row.output_snapshot_json else None,
            latency_ms=row.latency_ms, cost=row.cost, error_message=row.error_message,
            stage_run_id=row.stage_run_id, step_run_id=row.step_run_id,
            created_at=row.created_at,
        )

    def list_for_call_point(self, call_point_id: str) -> list[ModelInvocation]:
        rows = self._session.execute(
            select(GovernanceModelInvocationORM).where(
                GovernanceModelInvocationORM.call_point_id == call_point_id)
        ).scalars().all()
        return [self.get(r.id) for r in rows]
