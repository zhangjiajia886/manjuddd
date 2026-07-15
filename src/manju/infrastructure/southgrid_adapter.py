"""南格内网 AI 网关适配器（/ai-gateway/predict）。

南格内网模型（主 LLM、多模态 VL、Embedding、TTS）统一通过 predict 网关访问，
鉴权头使用 custcode / componentcode，请求体为 predict 风格。本适配器位于
infrastructure 层，向上实现 ModelGateway / EmbeddingGateway Port。

约束：api_key / custcode / componentcode 由构造参数（来自 Settings）传入，
绝不硬编码或写入返回快照。内网地址通常不可公网联调，故仅提供单测。
"""
import json
import time
import urllib.error
import urllib.request

from manju.application.model_governance.gateways import (
    GatewayRequest,
    GatewayResponse,
)
from manju.infrastructure.http_client import ProviderHTTPError

PROVIDER_ID = "southgrid"


class SouthGridGateway:
    """南格 predict 网关：支持 LLM / 多模态 / Embedding / TTS。

    鉴权头：apikey、custcode、componentcode。请求体约定 model + input；
    payload 中 messages/prompt/input 任一存在即可，其余字段透传。
    """

    def __init__(
        self,
        host: str,
        api_key: str,
        custcode: str,
        componentcode: str,
        timeout: float = 60.0,
    ) -> None:
        if not host:
            raise ValueError("SouthGridGateway requires a host")
        if not api_key or not custcode or not componentcode:
            raise ValueError(
                "SouthGridGateway requires api_key, custcode and componentcode"
            )
        self._host = host
        self._api_key = api_key
        self._custcode = custcode
        self._componentcode = componentcode
        self._timeout = timeout

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        payload = self._build_payload(request)
        started = time.perf_counter()
        body = self._post(payload)
        latency_ms = (time.perf_counter() - started) * 1000.0
        return GatewayResponse(output=self._extract(body), latency_ms=latency_ms, cost=0.0)

    def _build_payload(self, request: GatewayRequest) -> dict[str, object]:
        raw = dict(request.payload)
        raw.pop("task", None)
        body: dict[str, object] = {"model": request.model_id}
        if "messages" in raw:
            body["messages"] = raw.pop("messages")
        elif "input" in raw:
            body["input"] = raw.pop("input")
        else:
            body["input"] = raw.pop("prompt", "")
        body.update(raw)
        return body

    def _post(self, payload: dict[str, object]) -> dict[str, object]:
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(self._host, data=data, method="POST")
        request.add_header("Content-Type", "application/json")
        request.add_header("apikey", self._api_key)
        request.add_header("custcode", self._custcode)
        request.add_header("componentcode", self._componentcode)
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise ProviderHTTPError(f"southgrid http {exc.code}") from None
        except urllib.error.URLError as exc:
            raise ProviderHTTPError(f"southgrid url error: {exc.reason}") from None

    @staticmethod
    def _extract(body: dict[str, object]) -> dict[str, object]:
        """兼容 OpenAI 风格与 predict 原生返回，尽力抽取文本/向量。"""
        text = ""
        choices = body.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            message = choices[0].get("message")
            if isinstance(message, dict):
                text = str(message.get("content", ""))
        if not text and isinstance(body.get("output"), str):
            text = str(body["output"])
        embedding = None
        data = body.get("data")
        if isinstance(data, list) and data and isinstance(data[0], dict):
            embedding = data[0].get("embedding")
        return {"text": text, "embedding": embedding, "raw": body}
