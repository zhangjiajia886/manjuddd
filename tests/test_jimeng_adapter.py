"""即梦（Jimeng）适配器单元测试：打桩 urlopen，覆盖签名提交/轮询与结果解析。"""
import io
import json

import pytest

from manju.application.model_governance.gateways import GatewayRequest
from manju.infrastructure import jimeng_adapter
from manju.infrastructure.http_client import ProviderHTTPError
from manju.infrastructure.jimeng_adapter import JimengImageGateway


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _patch(monkeypatch, responder) -> dict:
    captured: dict = {"requests": []}

    def fake_urlopen(request, timeout=None):  # noqa: ANN001
        payload = json.loads(request.data.decode("utf-8")) if request.data else {}
        captured["requests"].append(
            {"url": request.full_url, "payload": payload,
             "headers": {k.lower(): v for k, v in request.header_items()}}
        )
        return _Resp(json.dumps(responder(request.full_url, payload)).encode("utf-8"))

    monkeypatch.setattr(jimeng_adapter.urllib.request, "urlopen", fake_urlopen)
    return captured


def test_requires_ak_sk() -> None:
    with pytest.raises(ValueError, match="access_key and secret_key"):
        JimengImageGateway(access_key="", secret_key="")


def test_submit_and_poll_returns_image(monkeypatch) -> None:
    state = {"polls": 0}

    def responder(url, payload):  # noqa: ANN001
        if "CVSync2AsyncSubmitTask" in url:
            return {"code": 10000, "data": {"task_id": "t-1"}, "message": "Success"}
        state["polls"] += 1
        if state["polls"] < 2:
            return {"data": {"status": "in_queue"}}
        return {"data": {"status": "done", "image_urls": ["https://img/a.png"]}}

    captured = _patch(monkeypatch, responder)
    gw = JimengImageGateway(
        access_key="AK", secret_key="SK", poll_interval=0, max_poll_seconds=10,
    )
    result = gw.invoke(
        GatewayRequest(
            call_point_id="shot.image.generate", provider_id="jimeng",
            model_id="jimeng", payload={"prompt": "猫", "width": 768, "task": "img"},
        )
    )

    assert result.output["image_urls"] == ["https://img/a.png"]
    # 提交请求带 V4 Authorization 头，prompt 与 req_key 进入 body，内部 task 不透传
    submit = captured["requests"][0]
    assert submit["headers"]["authorization"].startswith("HMAC-SHA256 Credential=AK/")
    assert submit["payload"]["prompt"] == "猫"
    assert submit["payload"]["req_key"] == "jimeng_high_aes_general_v21_L"
    assert "task" not in submit["payload"]


def test_submit_failure_raises(monkeypatch) -> None:
    def responder(url, payload):  # noqa: ANN001
        return {"code": 50411, "message": "bad prompt", "data": {}}

    _patch(monkeypatch, responder)
    gw = JimengImageGateway(access_key="AK", secret_key="SK", poll_interval=0)
    with pytest.raises(ProviderHTTPError, match="submit failed"):
        gw.invoke(
            GatewayRequest(
                call_point_id="shot.image.generate", provider_id="jimeng",
                model_id="jimeng", payload={"prompt": "x"},
            )
        )


def test_poll_failed_status_raises(monkeypatch) -> None:
    def responder(url, payload):  # noqa: ANN001
        if "Submit" in url:
            return {"data": {"task_id": "t-1"}}
        return {"data": {"status": "failed"}}

    _patch(monkeypatch, responder)
    gw = JimengImageGateway(access_key="AK", secret_key="SK", poll_interval=0)
    with pytest.raises(ProviderHTTPError, match="task failed"):
        gw.invoke(
            GatewayRequest(
                call_point_id="shot.image.generate", provider_id="jimeng",
                model_id="jimeng", payload={"prompt": "x"},
            )
        )
