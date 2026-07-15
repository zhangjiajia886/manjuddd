"""火山引擎签名工具（AWS Signature V4 风格 HMAC-SHA256）。

火山引擎 OpenAPI（含即梦 Visual 服务）使用 V4 签名。本模块只实现签名计算，
不持有任何密钥状态：AK/SK 由调用方（来自 Settings）逐次传入。

参考算法：
1. CanonicalRequest = METHOD\n URI\n CanonicalQuery\n CanonicalHeaders\n SignedHeaders\n HashedPayload
2. StringToSign = Algorithm\n RequestDate\n CredentialScope\n Hash(CanonicalRequest)
3. SigningKey = HMAC(HMAC(HMAC(HMAC(SK, Date), Region), Service), "request")
4. Signature = HexHMAC(SigningKey, StringToSign)
"""
import hashlib
import hmac
from datetime import UTC, datetime

ALGORITHM = "HMAC-SHA256"


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _signing_key(secret_key: str, date: str, region: str, service: str) -> bytes:
    """派生 V4 签名密钥。"""
    k_date = _hmac(secret_key.encode("utf-8"), date)
    k_region = _hmac(k_date, region)
    k_service = _hmac(k_region, service)
    return _hmac(k_service, "request")


def build_signed_headers(
    access_key: str,
    secret_key: str,
    host: str,
    region: str,
    service: str,
    action: str,
    version: str,
    query: dict[str, str],
    body: bytes,
    now: datetime | None = None,
) -> dict[str, str]:
    """计算火山引擎 V4 签名，返回需附加到请求的请求头集合。

    采用 POST + JSON body，query 仅含 Action 与 Version；签名头固定为
    content-type;host;x-content-sha256;x-date，与火山 Visual 服务一致。
    """
    moment = now or datetime.now(UTC)
    amz_date = moment.strftime("%Y%m%dT%H%M%SZ")
    short_date = moment.strftime("%Y%m%d")

    payload_hash = _sha256_hex(body)
    content_type = "application/json"

    full_query = {"Action": action, "Version": version, **query}
    canonical_query = "&".join(
        f"{k}={_uri_escape(full_query[k])}" for k in sorted(full_query)
    )

    canonical_headers = (
        f"content-type:{content_type}\n"
        f"host:{host}\n"
        f"x-content-sha256:{payload_hash}\n"
        f"x-date:{amz_date}\n"
    )
    signed_headers = "content-type;host;x-content-sha256;x-date"

    canonical_request = "\n".join(
        ["POST", "/", canonical_query, canonical_headers, signed_headers, payload_hash]
    )

    credential_scope = f"{short_date}/{region}/{service}/request"
    string_to_sign = "\n".join(
        [ALGORITHM, amz_date, credential_scope, _sha256_hex(canonical_request.encode("utf-8"))]
    )

    signing_key = _signing_key(secret_key, short_date, region, service)
    signature = hmac.new(
        signing_key, string_to_sign.encode("utf-8"), hashlib.sha256
    ).hexdigest()

    authorization = (
        f"{ALGORITHM} Credential={access_key}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )
    return {
        "Content-Type": content_type,
        "Host": host,
        "X-Date": amz_date,
        "X-Content-Sha256": payload_hash,
        "Authorization": authorization,
    }


def _uri_escape(value: str) -> str:
    """对查询参数值做 RFC3986 转义。"""
    from urllib.parse import quote

    return quote(str(value), safe="-_.~")
