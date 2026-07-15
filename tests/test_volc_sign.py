"""火山引擎 V4 签名工具测试：验证确定性与签名头结构。"""
from datetime import UTC, datetime

from manju.infrastructure.volc_sign import build_signed_headers


def _headers(now: datetime) -> dict[str, str]:
    return build_signed_headers(
        access_key="AK-test",
        secret_key="SK-test",
        host="visual.volcengineapi.com",
        region="cn-north-1",
        service="cv",
        action="CVSync2AsyncSubmitTask",
        version="2022-08-31",
        query={},
        body=b'{"req_key":"x","prompt":"y"}',
        now=now,
    )


def test_signed_headers_structure() -> None:
    headers = _headers(datetime(2026, 6, 11, 17, 0, 0, tzinfo=UTC))

    assert headers["Host"] == "visual.volcengineapi.com"
    assert headers["X-Date"] == "20260611T170000Z"
    assert len(headers["X-Content-Sha256"]) == 64
    auth = headers["Authorization"]
    assert auth.startswith("HMAC-SHA256 Credential=AK-test/20260611/cn-north-1/cv/request")
    assert "SignedHeaders=content-type;host;x-content-sha256;x-date" in auth
    assert "Signature=" in auth


def test_signature_is_deterministic() -> None:
    now = datetime(2026, 6, 11, 17, 0, 0, tzinfo=UTC)
    assert _headers(now)["Authorization"] == _headers(now)["Authorization"]


def test_signature_changes_with_time() -> None:
    a = _headers(datetime(2026, 6, 11, 17, 0, 0, tzinfo=UTC))["Authorization"]
    b = _headers(datetime(2026, 6, 11, 18, 0, 0, tzinfo=UTC))["Authorization"]
    assert a != b
