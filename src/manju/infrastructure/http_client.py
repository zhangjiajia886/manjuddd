"""infrastructure 层共享 HTTP 工具（标准库 urllib，无第三方依赖）。

集中处理 JSON 请求/响应与错误，错误信息保持脱敏（不含 Authorization 头与 Key）。
"""
import json
import urllib.error
import urllib.request
from collections.abc import Iterator


class ProviderHTTPError(RuntimeError):
    """供应商 HTTP 调用错误，错误信息已脱敏。"""


def request_json(
    url: str,
    method: str,
    api_key: str,
    payload: dict[str, object] | None = None,
    extra_headers: dict[str, str] | None = None,
    timeout: float = 60.0,
    provider: str = "provider",
) -> dict[str, object]:
    """发送 JSON 请求并解析响应，统一附带 Bearer 鉴权头。"""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Authorization", f"Bearer {api_key}")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    for key, value in (extra_headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ProviderHTTPError(f"{provider} http {exc.code}") from None
    except urllib.error.URLError as exc:
        raise ProviderHTTPError(f"{provider} url error: {exc.reason}") from None


def request_bytes(
    url: str,
    method: str,
    api_key: str,
    payload: dict[str, object] | None = None,
    extra_headers: dict[str, str] | None = None,
    timeout: float = 60.0,
    provider: str = "provider",
) -> tuple[bytes, str]:
    """发送 JSON 请求并返回原始字节与 Content-Type（用于音频/图片等二进制响应）。"""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Authorization", f"Bearer {api_key}")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    for key, value in (extra_headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read(), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        raise ProviderHTTPError(f"{provider} http {exc.code}") from None
    except urllib.error.URLError as exc:
        raise ProviderHTTPError(f"{provider} url error: {exc.reason}") from None


def stream_sse_lines(
    url: str,
    method: str,
    api_key: str,
    payload: dict[str, object] | None = None,
    extra_headers: dict[str, str] | None = None,
    timeout: float = 120.0,
    provider: str = "provider",
) -> Iterator[str]:
    """发送 JSON 请求并按行迭代 SSE 响应体的 ``data:`` 负载（不含前缀）。

    适配 OpenAI 兼容流式接口（``stream=true``）：响应是若干 ``data: {...}`` 行，
    以 ``data: [DONE]`` 结束。本函数只剥离 ``data:`` 前缀并产出原始负载字符串，
    解析交由调用方，保持 infrastructure 层通用。
    """
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Authorization", f"Bearer {api_key}")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    request.add_header("Accept", "text/event-stream")
    for key, value in (extra_headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            for raw_line in response:
                line = raw_line.decode("utf-8", errors="ignore").strip()
                if not line or not line.startswith("data:"):
                    continue
                payload_str = line[len("data:") :].strip()
                if payload_str == "[DONE]":
                    return
                yield payload_str
    except urllib.error.HTTPError as exc:
        raise ProviderHTTPError(f"{provider} http {exc.code}") from None
    except urllib.error.URLError as exc:
        raise ProviderHTTPError(f"{provider} url error: {exc.reason}") from None
