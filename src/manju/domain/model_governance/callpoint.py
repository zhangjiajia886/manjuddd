"""ModelCallPoint / ModelBinding / WorkflowModelBinding。

这些实体承载核心治理规则。ModelCallPoint 声明工作流中某个需要模型的位置
的要求；ModelBinding 将具体供应商/模型/能力绑定到调用点，并强制所有绑定规则。
"""
from dataclasses import dataclass, field
from uuid import uuid4

from manju.domain.model_governance.capability import ModelCapability
from manju.domain.model_governance.provider import ModelProvider
from manju.domain.model_governance.selection import ModelSelectionPolicy
from manju.domain.model_governance.values import CallMode, Modality


@dataclass
class ModelCallPoint:
    id: str
    call_point_id: str
    name: str
    modality: Modality
    requires_structured_output: bool = False
    requires_reference_image: bool = False
    is_async_media: bool = False
    selection_policy: ModelSelectionPolicy = field(default_factory=ModelSelectionPolicy)

    @classmethod
    def create(
        cls,
        call_point_id: str,
        name: str,
        modality: Modality,
        requires_structured_output: bool = False,
        requires_reference_image: bool = False,
        is_async_media: bool = False,
        selection_policy: ModelSelectionPolicy | None = None,
    ) -> "ModelCallPoint":
        """工厂方法：创建调用点并生成唯一 id。"""
        return cls(
            id=str(uuid4()),
            call_point_id=call_point_id,
            name=name,
            modality=modality,
            requires_structured_output=requires_structured_output,
            requires_reference_image=requires_reference_image,
            is_async_media=is_async_media,
            selection_policy=selection_policy or ModelSelectionPolicy(),
        )

    def validate_capability(
        self,
        provider: ModelProvider,
        capability: ModelCapability,
    ) -> list[str]:
        """返回规则违反列表；空列表表示绑定合法。"""
        errors: list[str] = []

        if not provider.is_enabled:
            errors.append(f"provider {provider.provider_id} is disabled")
        if not provider.health.is_usable:
            errors.append(f"provider {provider.provider_id} is unavailable")

        if not capability.supports_modality(self.modality):
            errors.append(
                f"model {capability.model_id} does not support modality {self.modality}"
            )

        if self.requires_reference_image and not capability.supports_reference_image:
            errors.append(
                f"model {capability.model_id} does not support reference image"
            )

        if self.requires_structured_output and not capability.supports_structured_output:
            errors.append(
                f"model {capability.model_id} does not support structured output"
            )

        if self.is_async_media and not capability.supports_call_mode(CallMode.ASYNC_POLLING):
            errors.append(
                f"async media call point requires async_polling on {capability.model_id}"
            )

        return errors


@dataclass
class ModelBinding:
    id: str
    call_point_id: str
    provider_id: str
    model_id: str
    capability_snapshot: dict[str, object]
    is_default: bool = False

    @classmethod
    def create(
        cls,
        call_point: ModelCallPoint,
        provider: ModelProvider,
        capability: ModelCapability,
        is_default: bool = False,
    ) -> "ModelBinding":
        """工厂方法：校验绑定规则后创建绑定；默认绑定要求供应商处于可用状态。"""
        errors = call_point.validate_capability(provider, capability)
        if errors:
            raise ValueError(f"Invalid model binding: {errors}")
        if is_default and not provider.is_available:
            raise ValueError(
                f"provider {provider.provider_id} cannot be selected as default model"
            )
        return cls(
            id=str(uuid4()),
            call_point_id=call_point.call_point_id,
            provider_id=provider.provider_id,
            model_id=capability.model_id,
            capability_snapshot=capability.snapshot(),
            is_default=is_default,
        )

    def snapshot(self) -> dict[str, object]:
        """导出绑定快照，供 WorkflowModelBinding 与 StageRun 固化使用。"""
        return {
            "binding_id": self.id,
            "call_point_id": self.call_point_id,
            "provider_id": self.provider_id,
            "model_id": self.model_id,
            "is_default": self.is_default,
            "capability": self.capability_snapshot,
        }


@dataclass
class WorkflowModelBinding:
    id: str
    workflow_run_id: str
    call_point_id: str
    binding_snapshot: dict[str, object]

    @classmethod
    def from_binding(
        cls,
        workflow_run_id: str,
        binding: ModelBinding,
    ) -> "WorkflowModelBinding":
        """从 ModelBinding 生成工作流级绑定快照，供 WorkflowRun 创建时固化。"""
        return cls(
            id=str(uuid4()),
            workflow_run_id=workflow_run_id,
            call_point_id=binding.call_point_id,
            binding_snapshot=binding.snapshot(),
        )
