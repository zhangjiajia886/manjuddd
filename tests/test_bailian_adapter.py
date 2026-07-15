"""百炼（DashScope）适配器单元测试：打桩 urlopen，覆盖 LLM 与异步图片轮询。"""
import io
import json

import pytest

from manju.application.model_governance.gateways import GatewayRequest
from manju.infrastructure import http_client
from manju.infrastructure.bailian_adapter import (
    BailianImageGateway,
    BailianLLMGateway,
)
from manju.infrastructure.http_client import ProviderHTTPError


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _make_urlopen(responder):
    """根据 (url, method) 返回预设响应体的 urlopen 替身。"""

    def fake_urlopen(request, timeout=None):  # noqa: ANN001
        body = responder(request.full_url, request.get_method(), request)
        return _Resp(json.dumps(body).encode("utf-8"))

    return fake_urlopen


def test_llm_gateway_invoke(monkeypatch) -> None:
    def responder(url, method, request):  # noqa: ANN001
        assert url.endswith("/chat/completions")
        payload = json.loads(request.data.decode("utf-8"))
        assert payload["model"] == "qwen-plus"
        assert payload["messages"] == [{"role": "user", "content": "讲故事"}]
        assert "task" not in payload
        return {
            "choices": [{"message": {"role": "assistant", "content": "好的"}}],
            "usage": {"total_tokens": 9},
        }

    monkeypatch.setattr(http_client.urllib.request, "urlopen", _make_urlopen(responder))
    gateway = BailianLLMGateway(api_key="sk-x")
    result = gateway.invoke(
        GatewayRequest(
            call_point_id="story.intent.analysis", provider_id="bailian",
            model_id="qwen-plus", payload={"prompt": "讲故事", "task": "intent"},
        )
    )
    assert result.output["text"] == "好的"
    assert result.output["usage"]["total_tokens"] == 9


def test_image_gateway_submit_and_poll(monkeypatch) -> None:
    calls = {"submit": 0, "poll": 0}

    def responder(url, method, request):  # noqa: ANN001
        if method == "POST":
            calls["submit"] += 1
            assert "X-Dashscope-Async" in {k.title(): v for k, v in request.header_items()} \
                or any(k.lower() == "x-dashscope-async" for k, _ in request.header_items())
            return {"output": {"task_id": "task-123", "task_status": "PENDING"}}
        calls["poll"] += 1
        # 第一次轮询仍在跑，第二次成功
        if calls["poll"] < 2:
            return {"output": {"task_id": "task-123", "task_status": "RUNNING"}}
        return {
            "output": {
                "task_id": "task-123", "task_status": "SUCCEEDED",
                "results": [{"url": "https://oss/img.png"}],
            },
            "usage": {"image_count": 1},
        }

    monkeypatch.setattr(http_client.urllib.request, "urlopen", _make_urlopen(responder))
    gateway = BailianImageGateway(api_key="sk-x", poll_interval=0, max_poll_seconds=10)
    result = gateway.invoke(
        GatewayRequest(
            call_point_id="shot.image.generate", provider_id="bailian",
            model_id="wanx2.1-t2i-turbo",
            payload={"prompt": "一只橘猫", "size": "1024*1024"},
        )
    )
    assert result.output["image_urls"] == ["https://oss/img.png"]
    assert calls["submit"] == 1
    assert calls["poll"] == 2


def test_image_gateway_task_failed(monkeypatch) -> None:
    def responder(url, method, request):  # noqa: ANN001
        if method == "POST":
            return {"output": {"task_id": "t1", "task_status": "PENDING"}}
        return {"output": {"task_id": "t1", "task_status": "FAILED"}}

    monkeypatch.setattr(http_client.urllib.request, "urlopen", _make_urlopen(responder))
    gateway = BailianImageGateway(api_key="sk-x", poll_interval=0)
    with pytest.raises(ProviderHTTPError, match="FAILED"):
        gateway.invoke(
            GatewayRequest(
                call_point_id="shot.image.generate", provider_id="bailian",
                model_id="wanx2.1-t2i-turbo", payload={"prompt": "x"},
            )
        )


def test_gateways_require_api_key() -> None:
    with pytest.raises(ValueError, match="api_key"):
        BailianLLMGateway(api_key="")
    with pytest.raises(ValueError, match="api_key"):
        BailianImageGateway(api_key="")
