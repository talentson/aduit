import { describe, it, expect, vi } from 'vitest';
import { SseEventType, parseSseEvent } from './sseClient';

describe('SSE event parsing (contract)', () => {
  it('parses token event', () => {
    const raw = `event: token\nid: evt_1\ndata: {"delta": "审计"}\n\n`;
    const parsed = parseSseEvent(raw);
    expect(parsed.type).toBe(SseEventType.TOKEN);
    expect(parsed.id).toBe('evt_1');
    expect(parsed.payload).toEqual({ delta: '审计' });
  });

  it('parses done event', () => {
    const raw = `event: done\ndata: {"result": {"x": 1}}\n\n`;
    const parsed = parseSseEvent(raw);
    expect(parsed.type).toBe(SseEventType.DONE);
    expect(parsed.payload).toEqual({ result: { x: 1 } });
  });

  it('parses error event', () => {
    const raw = `event: error\ndata: {"code": "E_TIMEOUT", "message": "timeout"}\n\n`;
    const parsed = parseSseEvent(raw);
    expect(parsed.type).toBe(SseEventType.ERROR);
    expect(parsed.payload.code).toBe('E_TIMEOUT');
  });
});
