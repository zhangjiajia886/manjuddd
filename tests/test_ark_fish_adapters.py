"""ARK 视频与 Fish TTS 适配器单元测试：打桩 urlopen。"""
import io
import json

import pytest

from manju.application.model_governance.gateways import GatewayRequest
from manju.infrastructure import http_client
from manju.infrastructure.ark_adapter import ArkVideoGateway
from manju.infrastructure.fish_adapter import FishAudioGateway
from manju.infrastructure.http_client import ProviderHTTPError


class _Resp(io.BytesIO):
    def __init__(self, data: bytes, content_type: str = "application/json") -> None:
        super().__init__(data)
        self.headers = {"Content-Type": content_type}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


# --- ARK video ---

def test_ark_requires_api_key() -> None:
    with pytest.raises(ValueError, match="api_key"):
        ArkVideoGateway(api_key="")


def test_ark_submit_and_poll(monkeypatch) -> None:
    state = {"polls": 0, "submit_payload": None}

    def fake_urlopen(request, timeout=None):  # noqa: ANN001
        if request.get_method() == "POST":
            state["submit_payload"] = json.loads(request.data.decode("utf-8"))
            return _Resp(json.dumps({"id": "task-9"}).encode())
        state["polls"] += 1
        if state["polls"] < 2:
            return _Resp(json.dumps({"status": "running"}).encode())
        return _Resp(
            json.dumps({"status": "succeeded",
                        "content": {"video_url": "https://v/out.mp4"}}).encode()
        )

    monkeypatch.setattr(http_client.urllib.request, "urlopen", fake_urlopen)
    gw = ArkVideoGateway(api_key="ark-x", poll_interval=0, max_poll_seconds=10)
    result = gw.invoke(
        GatewayRequest(
            call_point_id="shot.video.generate", provider_id="ark",
            model_id="doubao-seedance", payload={"prompt": "猫跑", "task": "vid"},
        )
    )

    assert result.output["video_url"] == "https://v/out.mp4"
    assert state["polls"] == 2
    content = state["submit_payload"]["content"]
    assert content == [{"type": "text", "text": "猫跑"}]
    assert "task" not in state["submit_payload"]


def test_ark_first_frame_image_appended(monkeypatch) -> None:
    captured = {}

    def fake_urlopen(request, timeout=None):  # noqa: ANN001
        if request.get_method() == "POST":
            captured["payload"] = json.loads(request.data.decode("utf-8"))
            return _Resp(json.dumps({"id": "t"}).encode())
        return _Resp(json.dumps({"status": "succeeded", "content": {}}).encode())

    monkeypatch.setattr(http_client.urllib.request, "urlopen", fake_urlopen)
    gw = ArkVideoGateway(api_key="ark-x", poll_interval=0)
    gw.invoke(
        GatewayRequest(
            call_point_id="shot.video.generate", provider_id="ark",
            model_id="m", payload={"prompt": "p", "first_frame_image": "https://i/a.png"},
        )
    )
    types = [c["type"] for c in captured["payload"]["content"]]
    assert types == ["text", "image_url"]


def test_ark_task_failed(monkeypatch) -> None:
    def fake_urlopen(request, timeout=None):  # noqa: ANN001
        if request.get_method() == "POST":
            return _Resp(json.dumps({"id": "t"}).encode())
        return _Resp(json.dumps({"status": "failed"}).encode())

    monkeypatch.setattr(http_client.urllib.request, "urlopen", fake_urlopen)
    gw = ArkVideoGateway(api_key="ark-x", poll_interval=0)
    with pytest.raises(ProviderHTTPError, match="task failed"):
        gw.invoke(
            GatewayRequest(
                call_point_id="shot.video.generate", provider_id="ark",
                model_id="m", payload={"prompt": "p"},
            )
        )


# --- Fish TTS ---

def test_fish_requires_api_key() -> None:
    with pytest.raises(ValueError, match="api_key"):
        FishAudioGateway(api_key="")


def test_fish_tts_returns_base64_audio(monkeypatch) -> None:
    captured = {}

    def fake_urlopen(request, timeout=None):  # noqa: ANN001
        captured["url"] = request.full_url
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return _Resp(b"\x00\x01audio", content_type="audio/mpeg")

    monkeypatch.setattr(http_client.urllib.request, "urlopen", fake_urlopen)
    gw = FishAudioGateway(api_key="fish-x", default_voice="voice-1")
    result = gw.invoke(
        GatewayRequest(
            call_point_id="audio.tts.generate", provider_id="fish",
            model_id="fish-tts", payload={"text": "你好世界"},
        )
    )

    assert captured["url"] == "https://api.fish.audio/v1/tts"
    assert captured["payload"]["text"] == "你好世界"
    assert captured["payload"]["reference_id"] == "voice-1"
    assert result.output["byte_size"] == 7
    assert result.output["content_type"] == "audio/mpeg"
    import base64
    assert base64.b64decode(result.output["audio_base64"]) == b"\x00\x01audio"
