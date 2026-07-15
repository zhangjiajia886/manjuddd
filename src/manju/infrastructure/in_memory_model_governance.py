"""模型治理上下文的内存仓储。

为 API 组合根（Container）与测试提供无数据库依赖的模型治理仓储，方法签名对齐
infrastructure/model_governance_repositories.py 的 SQLAlchemy 版本，便于将来替换实现。

额外提供 list_all() 以支撑列表类查询端点（如 GET /model-call-points），
SQLAlchemy 版可按相同语义补齐同名方法。
"""
from manju.domain.model_governance.callpoint import (
    ModelBinding,
    ModelCallPoint,
    WorkflowModelBinding,
)
from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.provider import ModelProvider


class InMemoryModelProviderRepository:
    """供应商仓储：按 provider_id 存取。"""

    def __init__(self) -> None:
        self._items: dict[str, ModelProvider] = {}

    def add(self, provider: ModelProvider) -> None:
        self._items[provider.provider_id] = provider

    def get(self, provider_id: str) -> ModelProvider | None:
        return self._items.get(provider_id)

    def list_all(self) -> list[ModelProvider]:
        return list(self._items.values())


class InMemoryModelCapabilityRepository:
    """能力仓储：支持按 id 或（供应商, 模型）查询。"""

    def __init__(self) -> None:
        self._items: dict[str, ModelCapability] = {}

    def add(self, capability: ModelCapability) -> None:
        self._items[capability.id] = capability

    def get(self, capability_id: str) -> ModelCapability | None:
        return self._items.get(capability_id)

    def get_for_model(self, provider_id: str, model_id: str) -> ModelCapability | None:
        for capability in self._items.values():
            if capability.provider_id == provider_id and capability.model_id == model_id:
                return capability
        return None

    def find_by_model(self, model_id: str) -> ModelCapability | None:
        """仅按 model_id 反查能力（取首个匹配）；用于试用时由模型反查供应商。"""
        for capability in self._items.values():
            if capability.model_id == model_id:
                return capability
        return None


class InMemoryModelCallPointRepository:
    """调用点仓储：按 call_point_id 存取，支持列出全部。"""

    def __init__(self) -> None:
        self._items: dict[str, ModelCallPoint] = {}

    def add(self, call_point: ModelCallPoint) -> None:
        self._items[call_point.call_point_id] = call_point

    def get(self, call_point_id: str) -> ModelCallPoint | None:
        return self._items.get(call_point_id)

    def list_all(self) -> list[ModelCallPoint]:
        return list(self._items.values())


class InMemoryModelBindingRepository:
    """绑定仓储：存取生产绑定与工作流级绑定快照。

    设为某调用点默认绑定时，自动清除该调用点其他绑定的默认标记，保证默认唯一。
    """

    def __init__(self) -> None:
        self._bindings: dict[str, ModelBinding] = {}
        self._workflow_bindings: dict[str, WorkflowModelBinding] = {}

    def add(self, binding: ModelBinding) -> None:
        if binding.is_default:
            for existing in self._bindings.values():
                if existing.call_point_id == binding.call_point_id and existing.is_default:
                    existing.is_default = False
        self._bindings[binding.id] = binding

    def get(self, binding_id: str) -> ModelBinding | None:
        return self._bindings.get(binding_id)

    def find_default_for_call_point(self, call_point_id: str) -> ModelBinding | None:
        for binding in self._bindings.values():
            if binding.call_point_id == call_point_id and binding.is_default:
                return binding
        return None

    def list_for_call_point(self, call_point_id: str) -> list[ModelBinding]:
        return [b for b in self._bindings.values() if b.call_point_id == call_point_id]

    def add_workflow_binding(self, binding: WorkflowModelBinding) -> None:
        self._workflow_bindings[binding.id] = binding

    def list_workflow_bindings(self, workflow_run_id: str) -> list[WorkflowModelBinding]:
        return [
            b
            for b in self._workflow_bindings.values()
            if b.workflow_run_id == workflow_run_id
        ]
