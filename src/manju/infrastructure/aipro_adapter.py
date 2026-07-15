"""Aipro 聚合平台适配器（OpenAI 兼容）。

Aipro（https://vip.aipro.love/v1）聚合 Claude / GPT / Gemini 等模型，暴露
OpenAI 兼容接口。本适配器复用通用 OpenAI 兼容网关与模型源。

约束：API Key 由构造参数（来自 Settings）传入，绝不硬编码或写入返回快照。
"""
from manju.infrastructure.openai_compat import (
    OpenAICompatLLMGateway,
    OpenAICompatModelSource,
)

PROVIDER_ID = "aipro"
DEFAULT_BASE_URL = "https://vip.aipro.love/v1"


class AiproLLMGateway(OpenAICompatLLMGateway):
    """Aipro 文本网关。"""

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 60.0,
    ) -> None:
        super().__init__(
            api_key=api_key, base_url=base_url, provider_id=PROVIDER_ID, timeout=timeout,
        )


class AiproModelSource(OpenAICompatModelSource):
    """Aipro 模型源。"""

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
    ) -> None:
        super().__init__(
            api_key=api_key, base_url=base_url, provider_id=PROVIDER_ID, timeout=timeout,
        )
