/**
 * R-H25：端口只由这一处供数。
 *
 * `frontend/vite.config.ts` 的 `/api` 代理与 `frontend/e2e/global-setup.ts` 的 `--port`
 * 都从这里取同一个值 —— 两边各写一个 8000 然后祈祷，就是这套旅程变成假门禁的那条缝。
 *
 * 为什么不是"globalSetup 里 set 一个 env、vite 去读"（实测 playwright@1.60.0）：
 * `node_modules/playwright/lib/runner/index.js` 的 `createGlobalSetupTasks()` 把
 * `createPluginSetupTasks(config)`（也就是 webServer → vite）排在 `config.globalSetups` **之前**，
 * 所以 globalSetup 再改 `process.env` 已经来不及传给 vite。
 * 结论：供数点必须是"同一个模块 + 同一个默认值"，要换端口就在 shell 里给 `HUSH_API_PORT=…`
 * （globalSetup 会把它规范化后写回 env，那是给**测试进程**读的，不是给 vite 读的）。
 */

import { execFileSync } from 'node:child_process'
import { connect } from 'node:net'

/** 现有开发流程的默认值：`npm run dev` + 手起的 :8000，一个字节都不变。 */
export const DEFAULT_HUSH_API_PORT = 8000

/** 与 `scripts/hush_server.py` 的 `READY_PATH` 同一个探针（最外层无认证，app/main.py:386）。 */
export const HUSH_READY_PATH = '/api/_health_ping'

/** 读 HUSH_API_PORT；非法值直接抛，不许静默回落到默认端口（回落 = 换个靶继续假装）。 */
export function hushApiPort(): number {
  const raw = process.env.HUSH_API_PORT
  if (raw === undefined || raw === '') return DEFAULT_HUSH_API_PORT
  const parsed = Number(raw)
  if (!Number.isInteger(parsed) || parsed < 1 || parsed > 65535) {
    throw new Error(`HUSH_API_PORT 必须是 1-65535 的整数，收到的是 ${JSON.stringify(raw)}`)
  }
  return parsed
}

/** vite 的代理目标（唯一一处拼这个字符串的地方）。 */
export function hushApiProxyTarget(port: number = hushApiPort()): string {
  return `http://localhost:${port}`
}

/** base_url 里的端口（port-file 的核对就靠它，别用字符串相等去猜）。 */
export function portOfBaseUrl(base: string): number | null {
  const m = /^https?:\/\/[^:/]+:(\d+)/.exec(base.trim())
  return m ? Number(m[1]) : null
}

/**
 * 有没有人 accept 这个端口（connect 探测，不 bind）。
 * 与执行器 `port_occupant()` 同一个口径：bind 试探在 Windows 上受 SO_REUSEADDR 影响，
 * 会把"已被占用"读成"可用"，那正是 R-H25 要防的假绿。
 */
export function isPortInUse(port: number, timeoutMs = 800): Promise<boolean> {
  return new Promise((resolve) => {
    const sock = connect({ host: '127.0.0.1', port })
    const done = (value: boolean): void => {
      sock.destroy()
      resolve(value)
    }
    sock.setTimeout(timeoutMs, () => done(false))
    sock.once('connect', () => done(true))
    sock.once('error', () => done(false))
    sock.once('timeout', () => done(false))
  })
}

/**
 * netstat 上这个端口的 LISTENING 行 + PID。
 * 取不到 PID（非 Windows / netstat 不在 PATH）时 pids 为空、raw 为空串，
 * 调用方必须把"取不到"照原样写进错误里 —— 不许读成"没人监听"（同一个仓库已经抓过六次这个形状）。
 */
export function listeningPids(port: number): { pids: string[]; raw: string } {
  let out = ''
  try {
    out = execFileSync('netstat', ['-ano'], { encoding: 'utf8', maxBuffer: 16 * 1024 * 1024 })
  } catch {
    return { pids: [], raw: '' }
  }
  const lines = out.split(/\r?\n/).filter((ln) => {
    const m = new RegExp(`^\\s*TCP\\s+\\S+:${port}\\s+\\S+\\s+LISTENING`, 'i').test(ln)
    return m
  })
  const pids = lines.map((ln) => (ln.trim().split(/\s+/).pop() ?? '')).filter(Boolean)
  return { pids, raw: lines.join(' | ') }
}

/** 给人看的那一句：谁在监听 :P（PID 来自 netstat 原样一行）。 */
export function occupantSentence(port: number): string {
  const { pids, raw } = listeningPids(port)
  return pids.length
    ? `netstat 那一行：${raw} → 监听 :${port} 的 PID = ${pids.join(', ')}`
    : `PID 取不到（netstat 不可用或没有命中行）—— 但 connect 127.0.0.1:${port} 真的成功了`
}
