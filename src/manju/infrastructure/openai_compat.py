"""OpenAI 兼容供应商的通用网关与模型源（infrastructure 层）。

许多供应商（哈吉米/百炼/Aipro 等）都暴露 OpenAI 兼容的 /chat/completions 与
/models 接口。本模块抽出通用实现，供这些供应商复用，避免重复代码。

约束：API Key 由构造参数（来自 Settings）传入，绝不硬编码或写入返回快照。
"""
import json
import time
from collections.abc import Iterable, Iterator

from manju.application.model_governance.catalog import ModelCatalogEntry
from manju.application.model_governance.gateways import (
    GatewayRequest,
    GatewayResponse,
)
from manju.domain.model_governance.values import Modality
from manju.infrastructure.http_client import request_json, stream_sse_lines


class OpenAICompatLLMGateway:
    """OpenAI 兼容文本网关：POST {base_url}/chat/completions。

    payload 约定：messages 优先；否则用 prompt 包装为单条 user 消息；
    其余字段（temperature、max_tokens 等）原样透传，内部 task 字段不透传。
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        provider_id: str,
        timeout: float = 60.0,
    ) -> None:
        if not api_key:
            raise ValueError(f"{provider_id} gateway requires an api_key")
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._provider_id = provider_id
        self._timeout = timeout

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        payload = self._build_payload(request)
        url = f"{self._base_url}/chat/completions"
        started = time.perf_counter()
        body = request_json(
            url, "POST", self._api_key, payload=payload,
            timeout=self._timeout, provider=self._provider_id,
        )
        latency_ms = (time.perf_counter() - started) * 1000.0
        return GatewayResponse(output=self._extract(body), latency_ms=latency_ms, cost=0.0)

    def _build_payload(self, request: GatewayRequest) -> dict[str, object]:
        raw = dict(request.payload)
        messages = raw.pop("messages", None)
        if messages is None:
            prompt = raw.pop("prompt", "")
            messages = [{"role": "user", "content": str(prompt)}]
        raw.pop("task", None)
        return {"model": request.model_id, "messages": messages, **raw}

    @staticmethod
    def _extract(body: dict[str, object]) -> dict[str, object]:
        text = ""
        choices = body.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            message = choices[0].get("message")
            if isinstance(message, dict):
                text = str(message.get("content", ""))
        return {"text": text, "usage": body.get("usage", {}), "raw": body}

    def stream(self, request: GatewayRequest) -> Iterator[str]:
        """流式生成：逐块产出增量文本（choices[0].delta.content）。"""
        payload = self._build_payload(request)
        payload["stream"] = True
        url = f"{self._base_url}/chat/completions"
        for chunk in stream_sse_lines(
            url, "POST", self._api_key, payload=payload,
            timeout=self._timeout, provider=self._provider_id,
        ):
            try:
                data = json.loads(chunk)
            except json.JSONDecodeError:
                continue
            choices = data.get("choices")
            if not (isinstance(choices, list) and choices):
                continue
            delta = choices[0].get("delta") if isinstance(choices[0], dict) else None
            if isinstance(delta, dict):
                piece = delta.get("content")
                if isinstance(piece, str) and piece:
                    yield piece


class OpenAICompatModelSource:
    """OpenAI 兼容模型源：GET {base_url}/models，同步轻量目录条目。

    OpenAI 兼容接口仅返回模型 id，模态无法可靠推断，统一标记为 TEXT。
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        provider_id: str,
        timeout: float = 30.0,
    ) -> None:
        if not api_key:
            raise ValueError(f"{provider_id} model source requires an api_key")
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self.provider_id = provider_id
        self._timeout = timeout

    def fetch(self) -> Iterable[ModelCatalogEntry]:
        body = request_json(
            f"{self._base_url}/models", "GET", self._api_key,
            timeout=self._timeout, provider=self.provider_id,
        )
        data = body.get("data", [])
        if not isinstance(data, list):
            return
        for item in data:
            if not isinstance(item, dict):
                continue
            model_id = str(item.get("id", "")).strip()
            if not model_id:
                continue
            yield ModelCatalogEntry(
                model_id=model_id,
                provider_id=self.provider_id,
                modality=Modality.TEXT,
                display_name=str(item.get("display_name", model_id)) or model_id,
            )
