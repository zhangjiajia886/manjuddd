"""阿里云百炼（DashScope）供应商适配器。

百炼提供两类接口：
- OpenAI 兼容接口（/compatible-mode/v1/chat/completions）：文本 LLM。
- DashScope 原生异步接口（text2image 提交 + tasks 轮询）：图片合成。

本适配器位于 infrastructure 层，使用共享 urllib HTTP 工具，向上实现：
- BailianLLMGateway：实现 ModelGateway Port，调 OpenAI 兼容 chat/completions。
- BailianImageGateway：实现 ModelGateway Port，提交异步图片任务并轮询直至完成。

约束：API Key 只从构造参数（来自 Settings）读取，绝不硬编码或写入返回快照。
"""
import json
import time
from collections.abc import Iterator

from manju.application.model_governance.gateways import (
    GatewayRequest,
    GatewayResponse,
)
from manju.infrastructure.http_client import (
    ProviderHTTPError,
    request_json,
    stream_sse_lines,
)

PROVIDER_ID = "bailian"
BAILIAN_COMPAT_BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"
# 百炼 /embeddings 单次 input 上限（text-embedding-v3 为 10 条），批量分页用。
_BATCH_LIMIT = 10


class BailianLLMGateway:
    """百炼文本大模型网关：OpenAI 兼容 /compatible-mode/v1/chat/completions。"""

    def __init__(
        self,
        api_key: str,
        api_base: str = "https://dashscope.aliyuncs.com/compatible-mode/v1",
        timeout: float = 60.0,
    ) -> None:
        if not api_key:
            raise ValueError("BailianLLMGateway requires an api_key")
        self._api_key = api_key
        self._api_base = api_base.rstrip("/")
        self._timeout = timeout

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        payload = self._build_payload(request)
        url = f"{self._api_base}/chat/completions"
        started = time.perf_counter()
        body = request_json(
            url, "POST", self._api_key, payload=payload,
            timeout=self._timeout, provider=PROVIDER_ID,
        )
        latency_ms = (time.perf_counter() - started) * 1000.0
        return GatewayResponse(
            output=self._extract_output(body), latency_ms=latency_ms, cost=0.0,
        )

    def _build_payload(self, request: GatewayRequest) -> dict[str, object]:
        raw = dict(request.payload)
        messages = raw.pop("messages", None)
        if messages is None:
            prompt = raw.pop("prompt", "")
            messages = [{"role": "user", "content": str(prompt)}]
        raw.pop("task", None)
        return {"model": request.model_id, "messages": messages, **raw}

    @staticmethod
    def _extract_output(body: dict[str, object]) -> dict[str, object]:
        text = ""
        choices = body.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            message = choices[0].get("message")
            if isinstance(message, dict):
                text = str(message.get("content", ""))
        return {"text": text, "usage": body.get("usage", {}), "raw": body}

    def stream(self, request: GatewayRequest) -> Iterator[str]:
        """流式生成：逐块产出增量文本（delta.content）。

        基于 OpenAI 兼容 chat/completions 的 ``stream=true`` 协议，
        百炼需在 stream_options 里开启 include_usage 才会下发用量，但本方法
        只关心增量文本，逐 chunk 解析 choices[0].delta.content。
        """
        payload = self._build_payload(request)
        payload["stream"] = True
        url = f"{self._api_base}/chat/completions"
        for chunk in stream_sse_lines(
            url, "POST", self._api_key, payload=payload,
            timeout=self._timeout, provider=PROVIDER_ID,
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


class BailianTextEmbedder:
    """百炼文本向量化：OpenAI 兼容 /embeddings（text-embedding-v3 等）。

    实现 TextEmbedder Port（``embed(text) -> tuple[float, ...]``），供小说知识库
    在配置了百炼凭证时做真实语义向量化，检索质量远高于离线 FakeTextEmbedder。
    """

    def __init__(
        self,
        api_key: str,
        api_base: str = BAILIAN_COMPAT_BASE,
        model: str = "text-embedding-v3",
        dim: int = 1024,
        timeout: float = 60.0,
    ) -> None:
        if not api_key:
            raise ValueError("BailianTextEmbedder requires an api_key")
        self._api_key = api_key
        self._api_base = api_base.rstrip("/")
        self.model = model
        self.dim = dim
        self._timeout = timeout

    def embed(self, text: str) -> tuple[float, ...]:
        url = f"{self._api_base}/embeddings"
        body = request_json(
            url, "POST", self._api_key,
            payload={"model": self.model, "input": text},
            timeout=self._timeout, provider=PROVIDER_ID,
        )
        data = body.get("data")
        if not (isinstance(data, list) and data and isinstance(data[0], dict)):
            raise ProviderHTTPError("bailian embeddings missing data")
        vector = data[0].get("embedding")
        if not isinstance(vector, list) or not vector:
            raise ProviderHTTPError("bailian embeddings missing embedding")
        return tuple(float(x) for x in vector)

    def embed_batch(self, texts: list[str]) -> list[tuple[float, ...]]:
        """批量向量化：一次请求多条，按批上限分页提交。

        text-embedding-v3 的 /embeddings 单次 input 上限为 10 条，超出会报错；
        故按 ``_BATCH_LIMIT`` 切片逐批请求，并按返回的 index 还原顺序，避免乱序。
        长篇入库相比逐条 embed 可把上千次 HTTP 往返压缩约一个数量级。
        """
        if not texts:
            return []
        url = f"{self._api_base}/embeddings"
        results: list[tuple[float, ...]] = []
        for start in range(0, len(texts), _BATCH_LIMIT):
            chunk = texts[start : start + _BATCH_LIMIT]
            body = request_json(
                url, "POST", self._api_key,
                payload={"model": self.model, "input": chunk},
                timeout=self._timeout, provider=PROVIDER_ID,
            )
            data = body.get("data")
            if not (isinstance(data, list) and len(data) == len(chunk)):
                raise ProviderHTTPError("bailian embeddings batch size mismatch")
            ordered = sorted(data, key=lambda d: int(d.get("index", 0)))
            for item in ordered:
                vector = item.get("embedding") if isinstance(item, dict) else None
                if not isinstance(vector, list) or not vector:
                    raise ProviderHTTPError("bailian embeddings missing embedding")
                results.append(tuple(float(x) for x in vector))
        return results


class BailianImageGateway:
    """百炼图片合成网关：DashScope 异步 text2image，提交后轮询 task 直至完成。

    payload 约定：prompt（必填），可选 size / n 等参数透传到 parameters。
    成功输出包含 image_urls 列表与原始响应。
    """

    def __init__(
        self,
        api_key: str,
        dashscope_base: str = "https://dashscope.aliyuncs.com",
        timeout: float = 60.0,
        poll_interval: float = 3.0,
        max_poll_seconds: float = 120.0,
    ) -> None:
        if not api_key:
            raise ValueError("BailianImageGateway requires an api_key")
        self._api_key = api_key
        self._base = dashscope_base.rstrip("/")
        self._timeout = timeout
        self._poll_interval = poll_interval
        self._max_poll_seconds = max_poll_seconds

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        started = time.perf_counter()
        task_id = self._submit(request)
        result = self._poll(task_id)
        latency_ms = (time.perf_counter() - started) * 1000.0
        return GatewayResponse(
            output=self._extract_output(result), latency_ms=latency_ms, cost=0.0,
        )

    def _submit(self, request: GatewayRequest) -> str:
        raw = dict(request.payload)
        raw.pop("task", None)
        prompt = raw.pop("prompt", "")
        reference_image = raw.pop("reference_image", None)

        if reference_image:
            # 图生图：通义万相图像编辑走 image2image 端点，base_image_url 接受
            # 公网 URL 或 base64 data URL；function 指定编辑功能（缺省指令编辑）。
            function = raw.pop("function", "description_edit")
            url = f"{self._base}/api/v1/services/aigc/image2image/image-synthesis"
            payload = {
                "model": request.model_id,
                "input": {
                    "function": str(function),
                    "prompt": str(prompt),
                    "base_image_url": str(reference_image),
                },
                "parameters": raw or {"n": 1},
            }
        else:
            url = f"{self._base}/api/v1/services/aigc/text2image/image-synthesis"
            payload = {
                "model": request.model_id,
                "input": {"prompt": str(prompt)},
                "parameters": raw or {"n": 1},
            }
        body = request_json(
            url, "POST", self._api_key, payload=payload,
            extra_headers={"X-DashScope-Async": "enable"},
            timeout=self._timeout, provider=PROVIDER_ID,
        )
        output = body.get("output", {})
        task_id = output.get("task_id") if isinstance(output, dict) else None
        if not task_id:
            raise ProviderHTTPError("bailian image submit missing task_id")
        return str(task_id)

    def _poll(self, task_id: str) -> dict[str, object]:
        url = f"{self._base}/api/v1/tasks/{task_id}"
        deadline = time.perf_counter() + self._max_poll_seconds
        while True:
            body = request_json(
                url, "GET", self._api_key, timeout=self._timeout, provider=PROVIDER_ID,
            )
            output = body.get("output", {})
            status = output.get("task_status") if isinstance(output, dict) else None
            if status == "SUCCEEDED":
                return body
            if status in {"FAILED", "CANCELED", "UNKNOWN"}:
                raise ProviderHTTPError(f"bailian image task {status}")
            if time.perf_counter() >= deadline:
                raise ProviderHTTPError("bailian image task timeout")
            time.sleep(self._poll_interval)

    @staticmethod
    def _extract_output(body: dict[str, object]) -> dict[str, object]:
        output = body.get("output", {})
        results = output.get("results", []) if isinstance(output, dict) else []
        urls = [
            r["url"] for r in results
            if isinstance(r, dict) and isinstance(r.get("url"), str)
        ]
        return {"image_urls": urls, "raw": body}
