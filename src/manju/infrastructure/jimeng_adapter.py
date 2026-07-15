"""火山引擎即梦（Jimeng）Visual API 适配器。

即梦图片走火山 Visual 异步接口：
- 提交：Action=CVSync2AsyncSubmitTask
- 轮询：Action=CVSync2AsyncGetResult

使用 V4 HMAC 签名（见 volc_sign）。AK/SK 由构造参数（来自 Settings）传入，
按火山规范 SK 直接参与签名（不做 base64 解码）。

约束：AK/SK 不硬编码、不写入返回快照；错误信息脱敏。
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
from manju.infrastructure.volc_sign import build_signed_headers

PROVIDER_ID = "jimeng"
SERVICE = "cv"
VERSION = "2022-08-31"


class JimengImageGateway:
    """即梦图片网关：V4 签名 + 异步提交/轮询。

    payload 约定：prompt（必填），可选 width/height/req_key 等透传。
    成功输出包含 image_urls（或 base64 数据）与原始响应。
    """

    def __init__(
        self,
        access_key: str,
        secret_key: str,
        host: str = "visual.volcengineapi.com",
        region: str = "cn-north-1",
        req_key: str = "jimeng_high_aes_general_v21_L",
        timeout: float = 60.0,
        poll_interval: float = 3.0,
        max_poll_seconds: float = 180.0,
    ) -> None:
        if not access_key or not secret_key:
            raise ValueError("JimengImageGateway requires access_key and secret_key")
        self._ak = access_key
        self._sk = secret_key
        self._host = host
        self._region = region
        self._req_key = req_key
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

    def _call(self, action: str, payload: dict[str, object]) -> dict[str, object]:
        body = json.dumps(payload).encode("utf-8")
        headers = build_signed_headers(
            access_key=self._ak, secret_key=self._sk, host=self._host,
            region=self._region, service=SERVICE, action=action, version=VERSION,
            query={}, body=body,
        )
        url = f"https://{self._host}/?Action={action}&Version={VERSION}"
        http_request = urllib.request.Request(url, data=body, method="POST")
        for key, value in headers.items():
            http_request.add_header(key, value)
        try:
            with urllib.request.urlopen(http_request, timeout=self._timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise ProviderHTTPError(f"jimeng http {exc.code}") from None
        except urllib.error.URLError as exc:
            raise ProviderHTTPError(f"jimeng url error: {exc.reason}") from None

    def _submit(self, request: GatewayRequest) -> str:
        raw = dict(request.payload)
        raw.pop("task", None)
        prompt = raw.pop("prompt", "")
        req_key = raw.pop("req_key", self._req_key)
        payload = {"req_key": req_key, "prompt": str(prompt), **raw}
        body = self._call("CVSync2AsyncSubmitTask", payload)
        data = body.get("data", {})
        task_id = data.get("task_id") if isinstance(data, dict) else None
        if not task_id:
            message = body.get("message") or body.get("ResponseMetadata", {})
            raise ProviderHTTPError(f"jimeng submit failed: {message}")
        return str(task_id)

    def _poll(self, task_id: str) -> dict[str, object]:
        deadline = time.perf_counter() + self._max_poll_seconds
        payload = {"req_key": self._req_key, "task_id": task_id}
        while True:
            body = self._call("CVSync2AsyncGetResult", payload)
            data = body.get("data", {})
            status = data.get("status") if isinstance(data, dict) else None
            if status == "done":
                return body
            if status in {"not_found", "expired", "failed"}:
                raise ProviderHTTPError(f"jimeng task {status}")
            if time.perf_counter() >= deadline:
                raise ProviderHTTPError("jimeng task timeout")
            time.sleep(self._poll_interval)

    @staticmethod
    def _extract_output(body: dict[str, object]) -> dict[str, object]:
        data = body.get("data", {})
        if not isinstance(data, dict):
            return {"image_urls": [], "raw": body}
        urls = data.get("image_urls") or []
        if not isinstance(urls, list):
            urls = []
        return {
            "image_urls": [u for u in urls if isinstance(u, str)],
            "binary_data_base64": data.get("binary_data_base64", []),
            "raw": body,
        }
