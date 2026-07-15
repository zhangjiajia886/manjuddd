"""ModelCapability——描述模型能力的轻充血实体。"""
from dataclasses import dataclass, field
from uuid import uuid4

from manju.domain.model_governance.values import CallMode, Modality, OutputType


@dataclass
class ModelCapability:
    id: str
    model_id: str
    provider_id: str
    modality: Modality
    supported_call_modes: frozenset[CallMode] = field(default_factory=frozenset)
    output_types: frozenset[OutputType] = field(default_factory=frozenset)
    supports_structured_output: bool = False
    supports_reference_image: bool = False
    supports_multi_image: bool = False
    supports_seed: bool = False
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    default_timeout_ms: int = 30_000

    @classmethod
    def create(
        cls,
        model_id: str,
        provider_id: str,
        modality: Modality,
        supported_call_modes: set[CallMode] | None = None,
        output_types: set[OutputType] | None = None,
        supports_structured_output: bool = False,
        supports_reference_image: bool = False,
        supports_multi_image: bool = False,
        supports_seed: bool = False,
        max_input_tokens: int | None = None,
        max_output_tokens: int | None = None,
        default_timeout_ms: int = 30_000,
    ) -> "ModelCapability":
        """工厂方法：创建能力实体；多图能力必须以参考图能力为前提。"""
        if supports_multi_image and not supports_reference_image:
            raise ValueError("multi-image support requires reference-image support")
        return cls(
            id=str(uuid4()),
            model_id=model_id,
            provider_id=provider_id,
            modality=modality,
            supported_call_modes=frozenset(supported_call_modes or {CallMode.SYNC}),
            output_types=frozenset(output_types or set()),
            supports_structured_output=supports_structured_output,
            supports_reference_image=supports_reference_image,
            supports_multi_image=supports_multi_image,
            supports_seed=supports_seed,
            max_input_tokens=max_input_tokens,
            max_output_tokens=max_output_tokens,
            default_timeout_ms=default_timeout_ms,
        )

    def supports_modality(self, modality: Modality) -> bool:
        """是否支持指定模态。"""
        return self.modality == modality

    def supports_call_mode(self, call_mode: CallMode) -> bool:
        """是否支持指定调用模式。"""
        return call_mode in self.supported_call_modes

    def supports_output_type(self, output_type: OutputType) -> bool:
        """是否支持指定输出类型。"""
        return output_type in self.output_types

    def snapshot(self) -> dict[str, object]:
        """导出能力快照，供 ModelBinding 固化绑定时的能力描述。"""
        return {
            "model_id": self.model_id,
            "provider_id": self.provider_id,
            "modality": str(self.modality),
            "supported_call_modes": sorted(str(m) for m in self.supported_call_modes),
            "output_types": sorted(str(o) for o in self.output_types),
            "supports_structured_output": self.supports_structured_output,
            "supports_reference_image": self.supports_reference_image,
            "supports_multi_image": self.supports_multi_image,
            "supports_seed": self.supports_seed,
            "max_input_tokens": self.max_input_tokens,
            "max_output_tokens": self.max_output_tokens,
            "default_timeout_ms": self.default_timeout_ms,
        }
