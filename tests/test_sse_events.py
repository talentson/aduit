"""QW-4.2: SSE 事件编码器契约测试。"""
from app.core.sse_events import SseEventType, encode_sse_event


def test_encode_token_event():
    raw = encode_sse_event(SseEventType.TOKEN, {"delta": "审计"}, event_id="evt_1")
    assert raw.startswith("event: token\n")
    assert "id: evt_1" in raw
    assert '"delta": "审计"' in raw or '"delta":"审计"' in raw


def test_encode_done_event_no_progress():
    raw = encode_sse_event(SseEventType.DONE, {"result": {"x": 1}})
    assert "event: done" in raw


def test_encode_error_event_with_code():
    raw = encode_sse_event(SseEventType.ERROR, {"code": "E_TIMEOUT", "message": "timeout"})
    assert "event: error" in raw
    assert "E_TIMEOUT" in raw
