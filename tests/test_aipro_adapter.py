"""Aipro 适配器单元测试：打桩 urlopen，覆盖 LLM 与模型源。"""
import io
import json

import pytest

from manju.application.model_governance.gateways import GatewayRequest
from manju.infrastructure import http_client
from manju.infrastructure.aipro_adapter import AiproLLMGateway, AiproModelSource


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _patch(monkeypatch, responder) -> dict:
    captured: dict = {}

    def fake_urlopen(request, timeout=None):  # noqa: ANN001
        captured["url"] = request.full_url
        captured["method"] = request.get_method()
        if request.data:
            captured["payload"] = json.loads(request.data.decode("utf-8"))
        return _Resp(json.dumps(responder(request.full_url)).encode("utf-8"))

    monkeypatch.setattr(http_client.urllib.request, "urlopen", fake_urlopen)
    return captured


def test_llm_requires_api_key() -> None:
    with pytest.raises(ValueError, match="api_key"):
        AiproLLMGateway(api_key="")


def test_llm_invoke(monkeypatch) -> None:
    captured = _patch(
        monkeypatch,
        lambda url: {
            "choices": [{"message": {"role": "assistant", "content": "答复"}}],
            "usage": {"total_tokens": 7},
        },
    )
    gateway = AiproLLMGateway(api_key="sk-x")
    result = gateway.invoke(
        GatewayRequest(
            call_point_id="story.intent.analysis", provider_id="aipro",
            model_id="claude-opus-4-6", payload={"prompt": "你好", "task": "intent"},
        )
    )
    assert result.output["text"] == "答复"
    assert captured["url"] == "https://vip.aipro.love/v1/chat/completions"
    assert captured["payload"]["model"] == "claude-opus-4-6"
    assert "task" not in captured["payload"]


def test_model_source_fetch(monkeypatch) -> None:
    captured = _patch(
        monkeypatch,
        lambda url: {"data": [{"id": "claude-opus-4-6"}, {"id": "gpt-4o"}]},
    )
    source = AiproModelSource(api_key="sk-x")
    entries = list(source.fetch())

    assert captured["url"] == "https://vip.aipro.love/v1/models"
    assert {e.model_id for e in entries} == {"claude-opus-4-6", "gpt-4o"}
    assert all(e.provider_id == "aipro" for e in entries)
