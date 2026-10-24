import { describe, it, expect } from 'vitest';
import axios, { type AxiosResponse } from 'axios';
import { AuditErrorCode, parseError } from './errorHandler';

/**
 * 服务端把"接下来该怎么做"写进了统一信封的 `message`
 * （`app/api/error_handler.py` 的 `_format_response`：`{code, message, data, request_id}`），
 * 而 D5 复审 N-R1-6 量到的形状是：401/403/404/500/503 这几支在前端被**换成写死的中文串**，
 * 原文到此为止。被丢掉的那句 403 恰好是唯一一条可执行的指示
 * （"产出者不能批准自己产出的结论，请换第二个账号"）。
 *
 * 这几条用例钉的是"那句话能到人眼前"，以及"服务端没说话时不许显示空串"。
 */
function httpError(status: number, body: unknown) {
  const response = {
    status,
    data: body,
    statusText: '',
    headers: {},
    config: {},
  } as AxiosResponse;
  return new axios.AxiosError(
    'Request failed with status code ' + status,
    'ERR_BAD_REQUEST',
    undefined,
    undefined,
    response
  );
}

describe('parseError 透传服务端 message（N-R1-6）', () => {
  it('403：服务端那句"换第二个账号"必须原样成为可见文案', () => {
    const serverSays = '产出者不能批准自己产出的结论，请由第二个人复核（本次已写入防篡改链）';
    const err = parseError(httpError(403, { code: 403, message: serverSays, data: { trail: 'ok' } }));
    expect(err.code).toBe(AuditErrorCode.FORBIDDEN);
    expect(err.message).toBe(serverSays);
    expect(err.status).toBe(403);
    expect(err.details).toEqual({ code: 403, message: serverSays, data: { trail: 'ok' } });
  });

  // 显式标成元组：不标的话 `it.each` 会把表推成 `(string | number)[][]`，
  // 回调参数变成 `string | number`，`httpError(status: number, …)` 在 tsc 下就不合法。
  const echoed: Array<[number, string]> = [
    [401, '账号在别处登录，请重新登录'],
    [404, '这个项目已经被归档，找不到活动副本'],
    [500, '服务器内部错误'],
    [503, '解析服务当前不可用（队列已满）'],
  ];
  it.each(echoed)('状态 %i：服务端说了什么就显示什么', (status, serverSays) => {
    expect(parseError(httpError(status, { message: serverSays })).message).toBe(serverSays);
  });

  const fallbacks: Array<[number, string]> = [
    [401, '登录已过期，请重新登录'],
    [403, '权限不足，无法执行此操作'],
    [404, '请求的资源不存在'],
    [500, '服务器内部错误，请联系管理员'],
    [503, '服务暂时不可用，请稍后重试'],
    [418, '操作失败，请稍后重试'],
  ];
  it.each(fallbacks)('状态 %i：服务端没说话时退回原来的写死串，不许空白', (status, fallback) => {
    expect(parseError(httpError(status, { message: '   ' })).message).toBe(fallback);
    expect(parseError(httpError(status, {})).message).toBe(fallback);
    expect(parseError(httpError(status, undefined)).message).toBe(fallback);
  });

  it('message 不是字符串时不许变成 [object Object]', () => {
    const err = parseError(httpError(403, { message: { nested: 'x' } }));
    expect(err.message).toBe('权限不足，无法执行此操作');
  });

  it('409 仍然走信封（这一支本来就没丢，钉住别在重构里丢回去）', () => {
    const serverSays = '还有 3 条高风险结论未复核（其中 1 条已标记复核但无人归属）';
    expect(parseError(httpError(409, { message: serverSays })).message).toBe(serverSays);
  });
});
