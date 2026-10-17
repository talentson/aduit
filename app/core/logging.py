"""Logging configuration for the audit system.

支持:
  - 标准 logging 接口(get_logger)
  - setup_logging 一次性配置
  - 自动挂载 RequestIDFilter(从 app.middleware.request_id 导入)
  - LOG_LEVEL 环境变量切换
  - R22: 可选 JSON 格式(LOG_JSON=true 开启)
  - R5 (2026-06-06): Windows GBK 编码兼容
      - LOG_DISABLE_EMOJI=true 自动去除 emoji
      - sys.stdout/stderr reconfigure 失败时,降级 backslashreplace
      - 提供 safe_print() 函数替代裸 print()
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
from datetime import datetime

# ─── R5: Emoji 过滤 (LOG_DISABLE_EMOJI=true 时生效) ───
_EMOJI_PATTERN = re.compile(
    "["
    "\U0001F600-\U0001F64F"  # emoticons
    "\U0001F300-\U0001F5FF"  # symbols & pictographs
    "\U0001F680-\U0001F6FF"  # transport & map symbols
    "\U0001F1E0-\U0001F1FF"  # flags (iOS)
    "\U00002500-\U00002BEF"  # chinese symbols / arrows
    "\U00002702-\U000027B0"  # dingbats
    "\U000024C2-\U0001F251"
    "\U0001F900-\U0001F9FF"  # supplemental symbols
    "\U0001FA00-\U0001FAFF"  # extended symbols
    "]+",
    flags=re.UNICODE,
)


def _strip_emoji(text: str) -> str:
    """去除字符串中的 emoji,Windows GBK 兼容。"""
    return _EMOJI_PATTERN.sub("", text)


def safe_print(*args, **kwargs):
    """R5: 替代裸 print() 的安全打印函数。

    行为:
      - 默认写到 stderr(避免污染 stdout 的 JSON 日志)
      - 自动应用 LOG_DISABLE_EMOJI
      - try-except 包裹,GBK 失败时降级 backslashreplace
    """
    msg = " ".join(str(a) for a in args)
    if os.environ.get("LOG_DISABLE_EMOJI", "false").lower() in ("1", "true", "yes"):
        msg = _strip_emoji(msg)
    try:
        sys.stderr.write(msg + "\n")
        sys.stderr.flush()
    except UnicodeEncodeError:
        # 终极 fallback: ASCII only
        try:
            sys.stderr.write(msg.encode("ascii", errors="backslashreplace").decode("ascii") + "\n")
        except Exception:
            pass


# ─── JSON Formatter (R22) ───
class JsonFormatter(logging.Formatter):
    """输出结构化 JSON,便于 ELK/Loki 聚合。

    字段:
      - timestamp: ISO 8601
      - level: INFO/WARN/ERROR
      - module: logger name
      - request_id: 从 contextvar 取
      - message: 日志内容
    """

    # 标准 LogRecord 字段(其他字段视为 extra)
    _STD_FIELDS = frozenset({
        "name", "msg", "args", "levelname", "levelno", "pathname", "filename",
        "module", "exc_info", "exc_text", "stack_info", "lineno", "funcName",
        "created", "msecs", "relativeCreated", "thread", "threadName",
        "processName", "process", "message", "asctime", "request_id",
    })

    def format(self, record: logging.LogRecord) -> str:
        payload: dict = {
            "timestamp": datetime.utcfromtimestamp(record.created).isoformat() + "Z",
            "level": record.levelname,
            "module": record.name,
            "request_id": getattr(record, "request_id", "-"),
            "message": record.getMessage(),
        }
        # 附加 extra 字段
        for k, v in record.__dict__.items():
            if k not in self._STD_FIELDS and not k.startswith("_"):
                try:
                    json.dumps(v)  # 试探是否可序列化
                    payload[k] = v
                except (TypeError, ValueError):
                    payload[k] = str(v)
        # 异常信息
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


class SafeFormatter(logging.Formatter):
    """R5: 安全格式化器,Windows GBK 兼容 + Emoji 过滤。

    - 默认 errors='backslashreplace' 而非 'strict',避免崩溃
    - LOG_DISABLE_EMOJI=true 时去除 message 中的 emoji
    """

    def __init__(self, fmt: str, disable_emoji: bool = False) -> None:
        super().__init__(fmt)
        self._disable_emoji = disable_emoji

    def format(self, record: logging.LogRecord) -> str:
        if self._disable_emoji:
            record.msg = _strip_emoji(str(record.msg)) if isinstance(record.msg, str) else record.msg
            if record.args:
                record.args = tuple(
                    _strip_emoji(str(a)) if isinstance(a, str) else a
                    for a in record.args
                )
        try:
            return super().format(record)
        except UnicodeEncodeError:
            # 终极 fallback: ASCII only
            try:
                msg = self.formatMessage(record)
                return msg.encode("ascii", errors="backslashreplace").decode("ascii")
            except Exception:
                return "[log encoding error]"


def get_logger(name: str = "audit") -> logging.Logger:
    """获取 logger 实例。返回标准 logging.Logger。"""
    return logging.getLogger(name)


# R71-R80: sensitive data scrubbing — redact passwords/tokens/secrets from
# log messages so they are never written to log files or stdout.
# Match key=value or key": "value" patterns and replace the value portion.
# Uses re.IGNORECASE flag (not inline (?i)) for Python 3.11+ compatibility.
_SENSITIVE_KEY_RE = re.compile(
    r"(password|passwd|pwd|secret|token|api[_-]?key|authorization|"
    r"access[_-]?token|refresh[_-]?token|private[_-]?key|client[_-]?secret)",
    re.IGNORECASE,
)
# key=value / key: value form — capture key, separator, and value.
_VALUE_PATTERN = re.compile(
    r"(password|passwd|pwd|secret|token|api[_-]?key|"
    r"authorization|access[_-]?token|refresh[_-]?token|"
    r"private[_-]?key|client[_-]?secret)"
    r"(\s*[=:]\s*)([^\s,;}\]\"]+)",
    re.IGNORECASE,
)
# Bearer <token>
_BEARER_PATTERN = re.compile(r"(Bearer\s+)([A-Za-z0-9\-_\.=]+)")


def scrub_sensitive(text: str) -> str:
    """R71-R80: redact sensitive values from a log message string.

    Replaces values associated with sensitive keys (password, token, secret,
    api_key, authorization, etc.) with '***REDACTED***'. Also redacts Bearer
    tokens. Operates on the rendered string only — never raises.
    """
    if not text:
        return text
    try:
        redacted = "***REDACTED***"
        # Bearer <token> first — so the token is gone before key=value
        # matching sees "Authorization: Bearer <token>".
        text = _BEARER_PATTERN.sub(
            lambda m: m.group(1) + redacted, text,
        )
        # key=value / key: value forms — preserve the separator, redact value.
        text = _VALUE_PATTERN.sub(
            lambda m: m.group(1) + m.group(2) + redacted, text,
        )
        return text
    except Exception:  # noqa: BLE001
        return text


class SensitiveDataFilter(logging.Filter):
    """R71-R80: filter that scrubs sensitive data from log records.

    Mutates record.msg and record.args so the redaction applies regardless of
    whether the formatter uses lazy % formatting. Safe to attach to any
    handler; never blocks a record.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            if isinstance(record.msg, str):
                record.msg = scrub_sensitive(record.msg)
            if record.args:
                record.args = tuple(
                    scrub_sensitive(a) if isinstance(a, str) else a
                    for a in record.args
                ) if isinstance(record.args, tuple) else record.args
        except Exception:  # noqa: BLE001
            pass
        return True


def log_event(
    logger_instance: logging.Logger,
    level: int,
    message: str,
    *,
    request_id: str | None = None,
    **fields: object,
) -> None:
    """R15: 结构化日志 helper,自动注入 request_id。

    用法:
        log_event(logger, logging.INFO, "user login", user_id=123, ip="1.2.3.4")
    """
    extra: dict[str, object] = dict(fields)
    if request_id is not None:
        extra["request_id"] = request_id
    logger_instance.log(level, message, extra=extra)


def setup_logging(level: str = "INFO") -> None:
    """配置日志输出格式。幂等,可多次调用。

    R22 增强:
      - 支持 JSON 格式: 设置环境变量 LOG_JSON=true
      - 默认仍是人类可读格式(便于开发调试)

    R5 增强 (2026-06-06):
      - Windows GBK 编码兼容:reconfigure 失败时降级
      - LOG_DISABLE_EMOJI=true 去除 emoji
      - SafeFormatter 替代标准 Formatter
    """
    root = logging.getLogger()
    # 清理已有 handler,避免重复输出
    for h in list(root.handlers):
        root.removeHandler(h)

    use_json = os.environ.get("LOG_JSON", "false").lower() in ("1", "true", "yes")
    disable_emoji = os.environ.get("LOG_DISABLE_EMOJI", "false").lower() in ("1", "true", "yes")

    if use_json:
        formatter: logging.Formatter = JsonFormatter()
    else:
        fmt = "%(asctime)s [%(levelname)s] %(name)s [%(request_id)s]: %(message)s"
        formatter = SafeFormatter(fmt, disable_emoji=disable_emoji)

    # R5: 选择 UTF-8 流(优先)或 fallback 到 errors='replace'
    stream = None
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")  # type: ignore[attr-defined]
        sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")  # type: ignore[attr-defined]
        stream = sys.stdout
    except (AttributeError, Exception):
        # Python < 3.7 或 reconfigure 失败
        try:
            stream = open(sys.stdout.fileno(), mode="w", encoding="utf-8", errors="backslashreplace", closefd=False)  # type: ignore[arg-type]
        except Exception:
            stream = sys.stdout  # 最后的 fallback

    handler = logging.StreamHandler(stream)
    handler.setFormatter(formatter)
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    # 挂上 request_id filter
    try:
        from app.middleware.request_id import RequestIDFilter
        for h in root.handlers:
            h.addFilter(RequestIDFilter())
    except Exception:
        # 早期加载时 middleware 还没就绪,容错
        pass

    # R71-R80: 挂上敏感数据脱敏 filter(在 RequestIDFilter 之后)
    try:
        for h in root.handlers:
            h.addFilter(SensitiveDataFilter())
    except Exception:
        pass

    # 抑制过吵的第三方库日志
    for noisy in ("httpx", "httpcore", "urllib3", "sqlalchemy.engine"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


__all__ = [
    "get_logger", "setup_logging", "JsonFormatter", "SafeFormatter",
    "safe_print", "_strip_emoji", "log_event",
    "SensitiveDataFilter", "scrub_sensitive",
]
