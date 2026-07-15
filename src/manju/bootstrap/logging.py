"""日志配置与密钥脱敏（§17.6）。

脱敏覆盖两条路径：
1. 结构化日志参数（record.args 为 Mapping）：按字段名命中敏感词则替换值。
2. 已格式化的消息正文：用正则识别常见密钥承载形式（Bearer Token、Authorization、
   api_key=... 等 key=value、OpenAI 风格 sk-xxx），把值替换为占位符。

字段名匹配区分两类敏感词：key/secret/token/password 等用子串匹配；ak/sk 易与
task/disk/stack 等正常词冲突，改用分隔符边界匹配（命中 jimeng_ak / volc.sk，放过 task）。
"""
import logging
import re
from collections.abc import Mapping
from typing import Any

REDACTED = "***REDACTED***"

# 子串即可命中的敏感词（出现在字段名任意位置）。
_SUBSTRING_WORDS = (
    "apikey", "api_key", "secret", "token", "password", "passwd", "credential", "private_key",
)
# 易冲突的短敏感词，仅在分隔符边界处命中（如 _ak/_sk/.ak），避免误伤 task/disk/stack。
_BOUNDARY_RE = re.compile(r"(?:^|[_\-.])(?:ak|sk)(?:$|[_\-.])")
# key 按分隔符边界或独立词命中，以免误伤 monkey/keyword。
_KEY_RE = re.compile(r"(?:^|[_\-.])key(?:$|[_\-.])")

# 消息正文中的密钥承载形式。
_MESSAGE_PATTERNS = (
    re.compile(r"(?i)(bearer\s+)([A-Za-z0-9._\-]{6,})"),
    re.compile(r"(?i)(authorization\s*[:=]\s*)(\S+)"),
    re.compile(
        r"(?i)\b((?:api[_\-]?key|apikey|secret|token|password|passwd|access[_\-]?key|ak|sk)"
        r"\s*[:=]\s*)([^\s,;&]+)"
    ),
    re.compile(r"\bsk-[A-Za-z0-9]{8,}\b"),
)


def _key_is_sensitive(key: str) -> bool:
    normalized = key.lower()
    if any(word in normalized for word in _SUBSTRING_WORDS):
        return True
    if _KEY_RE.search(normalized) or normalized == "key":
        return True
    if _BOUNDARY_RE.search(normalized) or normalized in ("ak", "sk"):
        return True
    return False


def redact_value(key: str, value: Any) -> Any:
    """按字段名判定是否脱敏其值。"""
    return REDACTED if _key_is_sensitive(key) else value


def redact_mapping(values: Mapping[str, Any]) -> dict[str, Any]:
    """对映射逐字段脱敏。"""
    return {key: redact_value(key, value) for key, value in values.items()}


def redact_text(message: str) -> str:
    """对已格式化的消息正文进行密钥值脱敏。"""
    result = message
    for pattern in _MESSAGE_PATTERNS:
        if pattern.groups >= 2:
            result = pattern.sub(lambda m: m.group(1) + REDACTED, result)
        else:
            result = pattern.sub(REDACTED, result)
    return result


class SecretRedactionFilter(logging.Filter):
    """日志过滤器：脱敏结构化参数与消息正文中的密钥。"""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, Mapping):
            record.args = redact_mapping(record.args)
        try:
            rendered = record.getMessage()
        except Exception:  # noqa: BLE001 - 渲染失败时退回原始 msg，避免日志中断
            return True
        redacted = redact_text(rendered)
        if redacted != rendered:
            record.msg = redacted
            record.args = ()
        return True


def configure_logging(debug: bool = False) -> None:
    """配置根日志级别、格式并挂载密钥脱敏过滤器。"""
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    root = logging.getLogger()
    if not any(isinstance(f, SecretRedactionFilter) for f in root.filters):
        root.addFilter(SecretRedactionFilter())
    for handler in root.handlers:
        if not any(isinstance(f, SecretRedactionFilter) for f in handler.filters):
            handler.addFilter(SecretRedactionFilter())
