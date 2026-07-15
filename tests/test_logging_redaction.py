"""日志密钥脱敏测试（§17.6）。"""
import logging

from manju.bootstrap.logging import (
    REDACTED,
    SecretRedactionFilter,
    configure_logging,
    redact_mapping,
    redact_text,
    redact_value,
)


def _record(msg: str, args=None) -> logging.LogRecord:
    return logging.LogRecord(
        name="test", level=logging.INFO, pathname=__file__, lineno=1,
        msg=msg, args=args, exc_info=None,
    )


def test_redact_value_field_name_substrings() -> None:
    assert redact_value("bailian_api_key", "secret-1") == REDACTED
    assert redact_value("provider_secret", "x") == REDACTED
    assert redact_value("milvus_token", "x") == REDACTED
    assert redact_value("db_password", "x") == REDACTED


def test_redact_value_ak_sk_boundary_only() -> None:
    # 命中：边界处的 ak/sk
    assert redact_value("jimeng_ak", "AKxxxx") == REDACTED
    assert redact_value("jimeng_sk", "SKxxxx") == REDACTED
    assert redact_value("ak", "x") == REDACTED
    # 放过：task/disk/stack/speaker 等含 ak/sk 子串的正常字段
    assert redact_value("task", "run") == "run"
    assert redact_value("disk_usage", 80) == 80
    assert redact_value("stack_trace", "...") == "..."
    assert redact_value("speaker", "alice") == "alice"


def test_redact_value_key_boundary_only() -> None:
    assert redact_value("api_key", "x") == REDACTED
    assert redact_value("key", "x") == REDACTED
    # monkey / keyword 不应误伤
    assert redact_value("monkey", "george") == "george"
    assert redact_value("keyword", "ddd") == "ddd"


def test_redact_mapping() -> None:
    out = redact_mapping({"bailian_api_key": "k", "model": "qwen-max", "jimeng_sk": "s"})
    assert out == {"bailian_api_key": REDACTED, "model": "qwen-max", "jimeng_sk": REDACTED}


def test_redact_text_bearer_and_kv_and_openai() -> None:
    auth = redact_text("Authorization: Bearer sk-abcdef123456")
    assert "sk-abcdef123456" not in auth
    assert REDACTED in auth
    assert "calling with " in redact_text("calling with api_key=sk-9f8e7d6c5b")
    assert "sk-9f8e7d6c5b" not in redact_text("calling with api_key=sk-9f8e7d6c5b")
    assert redact_text("token = abc123def456") == f"token = {REDACTED}"
    assert redact_text("leaked sk-ABCDEFGH12345678 here") == f"leaked {REDACTED} here"
    # 不含密钥的正文原样保留
    assert redact_text("trial run completed for qwen-max") == (
        "trial run completed for qwen-max"
    )


def test_filter_redacts_message_body() -> None:
    f = SecretRedactionFilter()
    record = _record("calling bailian with Bearer sk-supersecret123")
    assert f.filter(record) is True
    assert "sk-supersecret123" not in record.getMessage()
    assert REDACTED in record.getMessage()


def test_filter_redacts_mapping_args() -> None:
    f = SecretRedactionFilter()
    record = _record("config %s", {"bailian_api_key": "leak", "model": "qwen"})
    f.filter(record)
    assert record.args == {"bailian_api_key": REDACTED, "model": "qwen"}


def test_configure_logging_is_idempotent() -> None:
    configure_logging(debug=False)
    configure_logging(debug=False)
    root = logging.getLogger()
    filters = [f for f in root.filters if isinstance(f, SecretRedactionFilter)]
    assert len(filters) == 1
