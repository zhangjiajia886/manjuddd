"""LLM 供应商工厂（infrastructure 层）。

依据 Settings 中已配置的供应商凭证，装配可用的文本大模型网关与模型源。
供小说分析等「需要选择模型」的场景统一获取候选供应商、可选模型与对应网关。

约束：API Key 只从 Settings 读取，绝不硬编码或写入返回；未配置凭证的供应商不出现。
"""
from __future__ import annotations

from dataclasses import dataclass

from manju.application.model_governance.catalog import ProviderModelSource
from manju.application.model_governance.gateways import ModelGateway
from manju.bootstrap.settings import Settings
from manju.infrastructure.aipro_adapter import AiproLLMGateway, AiproModelSource
from manju.infrastructure.bailian_adapter import (
    BailianLLMGateway,
    BailianTextEmbedder,
)
from manju.infrastructure.openai_compat import OpenAICompatModelSource

BAILIAN_DEFAULT_BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"


@dataclass(frozen=True)
class LLMProviderInfo:
    """一个可用文本供应商的静态信息（用于前端展示与选择）。"""

    provider_id: str
    name: str
    default_model: str
    models_listable: bool


class LLMProviderFactory:
    """从 Settings 装配文本大模型网关、模型源与候选供应商清单。"""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    # -- 供应商清单 --------------------------------------------------------
    def list_providers(self) -> list[LLMProviderInfo]:
        """返回已配置可用（含 api_key）的文本供应商。"""
        s = self._settings
        providers: list[LLMProviderInfo] = []
        if s.bailian_api_key:
            providers.append(
                LLMProviderInfo(
                    provider_id="bailian",
                    name="阿里云百炼",
                    default_model="qwen-plus",
                    models_listable=True,
                )
            )
        if s.aipro_api_key:
            providers.append(
                LLMProviderInfo(
                    provider_id="aipro",
                    name="Aipro 聚合（Claude/GPT/Gemini）",
                    default_model=s.aipro_default_model,
                    models_listable=True,
                )
            )
        return providers

    def is_configured(self, provider_id: str) -> bool:
        return any(p.provider_id == provider_id for p in self.list_providers())

    def default_provider(self) -> LLMProviderInfo | None:
        providers = self.list_providers()
        return providers[0] if providers else None

    # -- 网关 --------------------------------------------------------------
    def build_gateway(self, provider_id: str, timeout: float = 180.0) -> ModelGateway:
        """按供应商 id 构造文本网关；未配置时抛错。

        timeout 默认放宽到 180s：小说分析的部分维度（人物谱/剧情结构/分集）
        产出较长 JSON，模型生成耗时可能超过通用 60s 默认值。
        """
        s = self._settings
        if provider_id == "bailian":
            if not s.bailian_api_key:
                raise ValueError("bailian provider is not configured")
            base = s.bailian_api_base or BAILIAN_DEFAULT_BASE
            return BailianLLMGateway(
                api_key=s.bailian_api_key, api_base=base, timeout=timeout,
            )
        if provider_id == "aipro":
            if not s.aipro_api_key:
                raise ValueError("aipro provider is not configured")
            return AiproLLMGateway(
                api_key=s.aipro_api_key,
                base_url=s.aipro_base_url or "https://vip.aipro.love/v1",
                timeout=timeout,
            )
        raise ValueError(f"unknown or unsupported llm provider: {provider_id}")

    def resolve_model(self, provider_id: str, model_id: str | None) -> str:
        """补齐模型 id：未指定时回退供应商默认模型。"""
        if model_id:
            return model_id
        for provider in self.list_providers():
            if provider.provider_id == provider_id and provider.default_model:
                return provider.default_model
        raise ValueError(f"no model specified and no default for provider {provider_id}")

    # -- 文本向量化（小说知识库语义检索）---------------------------------
    def build_text_embedder(self) -> BailianTextEmbedder | None:
        """构造真实文本向量化器；当前仅支持百炼，未配置则返回 None。

        返回 None 时由调用方回退离线 FakeTextEmbedder，保证无凭证也可用。
        """
        s = self._settings
        if s.bailian_api_key:
            base = s.bailian_api_base or BAILIAN_DEFAULT_BASE
            return BailianTextEmbedder(
                api_key=s.bailian_api_key,
                api_base=base,
                model=s.bailian_embedding_model,
            )
        return None

    # -- 模型列表 ----------------------------------------------------------
    def list_models(self, provider_id: str) -> list[str]:
        """拉取供应商的可选模型 id 列表（仅 OpenAI 兼容 /models 可列举）。"""
        s = self._settings
        source: ProviderModelSource | None = None
        if provider_id == "bailian" and s.bailian_api_key:
            source = OpenAICompatModelSource(
                api_key=s.bailian_api_key,
                base_url=s.bailian_api_base or BAILIAN_DEFAULT_BASE,
                provider_id="bailian",
            )
        elif provider_id == "aipro" and s.aipro_api_key:
            source = AiproModelSource(
                api_key=s.aipro_api_key,
                base_url=s.aipro_base_url or "https://vip.aipro.love/v1",
            )
        if source is None:
            return []
        return sorted({entry.model_id for entry in source.fetch()})
