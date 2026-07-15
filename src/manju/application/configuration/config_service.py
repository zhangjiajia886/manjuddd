"""配置中心应用服务。

C1 仅编排只读用例：从 ConfigStore 读取脱敏后的 RuntimeConfig，供「设置中心」展示。
preview/apply 写回与凭据探活在 C2/后续引入。

服务不直接 import get_settings，而由构造注入 settings_provider，便于测试替换。
"""
from __future__ import annotations

from collections.abc import Callable

from manju.bootstrap.settings import Settings
from manju.domain.configuration.runtime_config import RuntimeConfig
from manju.infrastructure.configuration_store import DotenvConfigStore


class ConfigService:
    """运行时配置读模型服务。"""

    def __init__(
        self,
        store: DotenvConfigStore,
        settings_provider: Callable[[], Settings],
    ) -> None:
        self._store = store
        self._settings_provider = settings_provider

    def get_runtime_config(self) -> RuntimeConfig:
        """读取当前运行时配置（secret 已脱敏）。"""
        return self._store.load(self._settings_provider())
