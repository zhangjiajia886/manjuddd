"""火山方舟 ARK 豆包 Seedance 视频生成适配器。

ARK 视频走异步任务接口：
- 提交：POST {base_url}/contents/generations/tasks
- 轮询：GET  {base_url}/contents/generations/tasks/{task_id}

鉴权为 Bearer ARK_API_KEY（OpenAI 风格）。本适配器位于 infrastructure 层，
使用共享 urllib HTTP 工具。

约束：API Key 由构造参数（来自 Settings）传入，绝不硬编码或写入返回快照。
"""
import time

from manju.application.model_governance.gateways import (
    GatewayRequest,
    GatewayResponse,
)
from manju.infrastructure.http_client import ProviderHTTPError, request_json

PROVIDER_ID = "ark"


class ArkVideoGateway:
    """ARK 视频网关：异步提交 + 轮询直至完成。

    payload 约定：prompt（文本提示）或 content（ARK 原生多模态内容数组）。
    可选 first_frame_image（首帧图 URL）会拼入 content。其余字段透传。
    成功输出包含 video_url 与原始响应。
    """

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://ark.cn-beijing.volces.com/api/v3",
        timeout: float = 60.0,
        poll_interval: float = 5.0,
        max_poll_seconds: float = 600.0,
    ) -> None:
        if not api_key:
            raise ValueError("ArkVideoGateway requires an api_key")
        self._api_key = api_key
        self._base = base_url.rstrip("/")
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
        content = raw.pop("content", None)
        if content is None:
            content = [{"type": "text", "text": str(raw.pop("prompt", ""))}]
            first_frame = raw.pop("first_frame_image", None)
            if first_frame:
                content.append(
                    {"type": "image_url", "image_url": {"url": str(first_frame)}}
                )
        payload = {"model": request.model_id, "content": content, **raw}
        url = f"{self._base}/contents/generations/tasks"
        body = request_json(
            url, "POST", self._api_key, payload=payload,
            timeout=self._timeout, provider=PROVIDER_ID,
        )
        task_id = body.get("id")
        if not task_id:
            raise ProviderHTTPError(f"ark submit failed: {body.get('error') or body}")
        return str(task_id)

    def _poll(self, task_id: str) -> dict[str, object]:
        url = f"{self._base}/contents/generations/tasks/{task_id}"
        deadline = time.perf_counter() + self._max_poll_seconds
        while True:
            body = request_json(
                url, "GET", self._api_key, timeout=self._timeout, provider=PROVIDER_ID,
            )
            status = body.get("status")
            if status == "succeeded":
                return body
            if status in {"failed", "cancelled"}:
                raise ProviderHTTPError(f"ark video task {status}")
            if time.perf_counter() >= deadline:
                raise ProviderHTTPError("ark video task timeout")
            time.sleep(self._poll_interval)

    @staticmethod
    def _extract_output(body: dict[str, object]) -> dict[str, object]:
        content = body.get("content", {})
        video_url = ""
        if isinstance(content, dict):
            video_url = str(content.get("video_url", ""))
        return {"video_url": video_url, "raw": body}
