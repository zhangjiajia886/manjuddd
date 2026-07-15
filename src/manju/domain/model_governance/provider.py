"""ModelProvider——半充血聚合。

只管理启用/禁用、健康状态与供应商级策略。
绝不存储 API Key、AK/SK 或 Token（这些属于 infrastructure 层的 secret）。
"""
from dataclasses import dataclass, field
from uuid import uuid4

from manju.domain.model_governance.values import (
    HealthState,
    ModelHealthStatus,
    ProviderStatus,
)

_SECRET_KEYS = {"api_key", "ak", "sk", "secret", "token", "password"}


@dataclass
class ModelProvider:
    id: str
    provider_id: str
    name: str
    status: ProviderStatus = ProviderStatus.ENABLED
    health: ModelHealthStatus = field(default_factory=ModelHealthStatus)
    provider_policy: dict[str, object] = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        provider_id: str,
        name: str,
        provider_policy: dict[str, object] | None = None,
    ) -> "ModelProvider":
        """工厂方法：创建供应商，拒绝在策略中夹带密钥类字段。"""
        policy = provider_policy or {}
        leaked = _SECRET_KEYS & {key.lower() for key in policy}
        if leaked:
            raise ValueError(f"ModelProvider must not store secrets: {sorted(leaked)}")
        return cls(
            id=str(uuid4()),
            provider_id=provider_id,
            name=name,
            provider_policy=dict(policy),
        )

    def enable(self) -> None:
        """启用供应商。"""
        self.status = ProviderStatus.ENABLED

    def disable(self) -> None:
        """禁用供应商。"""
        self.status = ProviderStatus.DISABLED

    @property
    def is_enabled(self) -> bool:
        """是否处于启用状态。"""
        return self.status == ProviderStatus.ENABLED

    @property
    def is_available(self) -> bool:
        """是否可用：同时启用且健康状态为 available。"""
        return self.is_enabled and self.health.is_available

    def report_health(
        self,
        state: HealthState,
        success_rate: float = 1.0,
        avg_latency_ms: float = 0.0,
    ) -> None:
        """上报健康状态，更新健康值对象。"""
        self.health = ModelHealthStatus(
            state=state,
            success_rate=success_rate,
            avg_latency_ms=avg_latency_ms,
        )

    def can_form_production_binding(self) -> bool:
        """是否可形成生产绑定：启用且健康状态可用。"""
        return self.is_enabled and self.health.is_usable
