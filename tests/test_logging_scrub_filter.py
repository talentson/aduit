"""`SensitiveDataFilter` 的两条硬性质：既不许漏秘密，也不许把记录弄丢。

起因是一枚被误判成"接口 500"的缺陷（复审/实现者票把它归给这条日志语句，实测不是 ——
`Handler.emit` 会吞掉格式化异常，请求照常返回）。真正的问题在别处，而且更坏：

`scrub_sensitive()` 认 "token: 值" 这种形状，而代码里最常见的写法恰好是
`logger.warning("…token: %s", e)` ⇒ **`%s` 被当成敏感值吃掉**，`record.args` 却留着；
随后 `msg % args` 抛 `TypeError`，logging 在 `emit` 里把它打到 stderr
（`--- Logging error ---`），**这一条记录整个不进 handler**。
实测：改造后 `handler.stream.getvalue()` 从 `''` 变成完整一行。

所以这里钉三件事：
1. 带敏感 key 的占位符消息必须**照样落地**，且 stderr 里不许出现 `--- Logging error ---`；
2. 落地时值仍然被脱敏（第 1 条不难，难的是别为了第 1 条把脱敏关掉）；
3. Bearer token 经 `args` 传进来时也要被脱掉 —— 旧实现只 scrub 裸 token 字符串本身，
   key 名在 msg 里、值在 args 里，两边各自都匹配不上模式，于是**原文进日志**。
"""

from __future__ import annotations

import logging
from io import StringIO

import pytest

from app.core.logging import SensitiveDataFilter


@pytest.fixture()
def sink() -> tuple[logging.Logger, StringIO]:
    """一个只挂我们这套 filter/formatter 的独立 logger，不污染 app 的真实 handler。"""
    name = "test_scrub_sink_ns"
    logger = logging.getLogger(name)
    old_handlers, old_propagate = list(logger.handlers), logger.propagate
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter("%(message)s"))
    handler.addFilter(SensitiveDataFilter())
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.DEBUG)
    try:
        yield logger, stream
    finally:
        logger.handlers = old_handlers
        logger.propagate = old_propagate


def test_placeholder_message_with_sensitive_key_is_not_dropped(
    sink: tuple[logging.Logger, StringIO], capsys: pytest.CaptureFixture[str]
) -> None:
    """"…token: %s" 这类日志必须落地：旧实现把 `%s` 脱掉后留下 args，记录整个消失。"""
    logger, stream = sink
    logger.warning("MFA验证失败 - 无效临时token: %s", ValueError("boom-detail"))
    out = stream.getvalue()
    assert "MFA验证失败" in out, f"记录被 logging 自己吞掉了（旧行为）：output={out!r}"
    assert "***REDACTED***" in out, f"脱敏必须照样发生：{out!r}"
    assert "boom-detail" not in out, f"token 位的值不许原文进日志：{out!r}"
    assert "--- Logging error ---" not in capsys.readouterr().err


def test_bearer_token_passed_via_args_is_redacted(
    sink: tuple[logging.Logger, StringIO], capsys: pytest.CaptureFixture[str]
) -> None:
    """key 名在 msg 里、值在 args 里 —— 旧实现两边各扫各的，Bearer 原文照抄进日志。"""
    logger, stream = sink
    token = "eyJhbGciOi.abc123_XYZ-def"
    logger.info("Authorization: Bearer %s", token)
    out = stream.getvalue()
    assert out.strip(), f"记录被丢弃：{out!r}"
    assert token not in out, f"Bearer token 泄漏进日志：{out!r}"
    assert "***REDACTED***" in out, out
    # 实测形状是 `Authorization: ***REDACTED*** ***REDACTED***`：连"Bearer"这个词也被
    # key=value 模式当成值脱掉了。多脱一个词不是泄漏，所以这里不锁前缀字样，只锁"值不见了"。
    assert "--- Logging error ---" not in capsys.readouterr().err


def test_plain_key_value_message_is_still_redacted(
    sink: tuple[logging.Logger, StringIO],
) -> None:
    """回归保护：这条过滤器存在的理由（值必须消失）不许因为"改成先渲染"而松掉。"""
    logger, stream = sink
    logger.warning("创建用户失败 password=hunter2 for alice")
    out = stream.getvalue()
    assert "hunter2" not in out, out
    assert "password=***REDACTED***" in out, out


def test_harmless_message_is_untouched(sink: tuple[logging.Logger, StringIO]) -> None:
    logger, stream = sink
    logger.info("项目 42 归档完成，共 7 份底稿")
    assert stream.getvalue().strip() == "项目 42 归档完成，共 7 份底稿"


def test_record_with_mismatched_args_survives_instead_of_vanishing(
    sink: tuple[logging.Logger, StringIO], capsys: pytest.CaptureFixture[str]
) -> None:
    """消息与参数本来就对不上（不是本过滤器造成的）时，也要留下痕迹而不是整条消失。"""
    logger, stream = sink
    logger.info("没有占位符但多给了一个参数", "extra-value")
    out = stream.getvalue()
    assert out.strip(), "格式对不上的记录被静默丢弃了"
    assert "没有占位符但多给了一个参数" in out, out
    assert "extra-value" in out, f"原料要留在记录里，否则事后无从追查：{out!r}"
    assert "--- Logging error ---" not in capsys.readouterr().err
