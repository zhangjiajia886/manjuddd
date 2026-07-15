"""ComfyUI 本地图片生成适配器。

ComfyUI 通过工作流图（prompt graph）生成图片：
- 提交：POST {base_url}/prompt  -> 返回 prompt_id
- 轮询：GET  {base_url}/history/{prompt_id} -> 完成后含 outputs.images

本适配器位于 infrastructure 层。ComfyUI 通常无 Bearer 鉴权（本地/内网），
故使用独立的无鉴权 HTTP 调用。

约束：不写入任何密钥；错误信息脱敏。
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

PROVIDER_ID = "comfyui"


class ComfyUIImageGateway:
    """ComfyUI 图片网关：提交工作流图并轮询 history 直至产出图片。

    payload 约定：workflow（ComfyUI prompt graph，必填）。
    成功输出包含 image_filenames 与原始 history 响应。
    """

    def __init__(
        self,
        base_url: str,
        timeout: float = 60.0,
        poll_interval: float = 2.0,
        max_poll_seconds: float = 300.0,
    ) -> None:
        if not base_url:
            raise ValueError("ComfyUIImageGateway requires a base_url")
        self._base = base_url.rstrip("/")
        self._timeout = timeout
        self._poll_interval = poll_interval
        self._max_poll_seconds = max_poll_seconds

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        workflow = dict(request.payload).get("workflow")
        if not isinstance(workflow, dict):
            raise ValueError("ComfyUI payload requires a 'workflow' graph dict")
        started = time.perf_counter()
        prompt_id = self._submit(workflow)
        history = self._poll(prompt_id)
        latency_ms = (time.perf_counter() - started) * 1000.0
        return GatewayResponse(
            output=self._extract_output(prompt_id, history),
            latency_ms=latency_ms, cost=0.0,
        )

    def _request(self, url: str, method: str, payload: dict | None) -> dict:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(url, data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise ProviderHTTPError(f"comfyui http {exc.code}") from None
        except urllib.error.URLError as exc:
            raise ProviderHTTPError(f"comfyui url error: {exc.reason}") from None

    def _submit(self, workflow: dict) -> str:
        body = self._request(f"{self._base}/prompt", "POST", {"prompt": workflow})
        prompt_id = body.get("prompt_id")
        if not prompt_id:
            raise ProviderHTTPError("comfyui submit missing prompt_id")
        return str(prompt_id)

    def _poll(self, prompt_id: str) -> dict:
        url = f"{self._base}/history/{prompt_id}"
        deadline = time.perf_counter() + self._max_poll_seconds
        while True:
            body = self._request(url, "GET", None)
            if prompt_id in body:
                return body
            if time.perf_counter() >= deadline:
                raise ProviderHTTPError("comfyui task timeout")
            time.sleep(self._poll_interval)

    @staticmethod
    def _extract_output(prompt_id: str, history: dict) -> dict[str, object]:
        entry = history.get(prompt_id, {})
        outputs = entry.get("outputs", {}) if isinstance(entry, dict) else {}
        filenames: list[str] = []
        for node in outputs.values() if isinstance(outputs, dict) else []:
            for image in (node or {}).get("images", []) if isinstance(node, dict) else []:
                name = image.get("filename") if isinstance(image, dict) else None
                if name:
                    filenames.append(str(name))
        return {"image_filenames": filenames, "raw": history}
