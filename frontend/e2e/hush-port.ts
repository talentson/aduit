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

/**
 * 自家孤儿识别用的观测面（R-H42：**只认不杀**）。
 *
 * 为什么需要它：`globalTeardown` 那条硬杀兜底（`child.kill()`）会留下执行器自己的 uvicorn 树，
 * 而拆场的收割与端口复核全在**执行器进程内** —— 驱动被打断时它们没机会跑，:8000 就被自家孤儿占死
 * （Task 7 的 T1 变异实测过一次）。旧文案只印 netstat 那一行与 PID，读者看不出那是自家孤儿
 * 还是别人的服务，处置只能现场想；而"归属"写错正是本轮 §11.2 翻车的根因。
 *
 * 三条口径：
 *   1. 只**告知**，绝不自动杀 —— 判定依赖 `Get-CimInstance` 成功，猜错一次就杀了别人的进程。
 *   2. **量不到就说量不到**，不折成"不是 HUSH 的"（与 `port_listener_pids` 那套三态同一口径，签名级约束）。
 *   3. 沿 `ParentProcessId` 上走最多 5 层，见到断链/环就停；把**最上层活祖先**的 PID 与创建时间一起印出来。
 */
const ORPHAN_WALK_LIMIT = 5

interface ProcessRow {
  pid: string
  ppid: string
  commandLine: string
  created: string
}

/** PowerShell 5.1 的输出码页与 node 的 utf8 解码不一致 ⇒ 在命令里把控制台输出编码钉成 UTF-8。 */
const PS_PREFIX = '[Console]::OutputEncoding=[Text.Encoding]::UTF8; '

function queryProcessRow(pid: string): ProcessRow | null {
  const ps =
    `${PS_PREFIX}Get-CimInstance Win32_Process -Filter 'ProcessId=${pid}' | ` +
    'Select-Object ProcessId,ParentProcessId,CommandLine,CreationDate | ConvertTo-Json -Compress'
  let out: string
  try {
    out = execFileSync('powershell', ['-NoProfile', '-Command', ps], {
      encoding: 'utf8',
      maxBuffer: 8 * 1024 * 1024,
    })
  } catch (err) {
    throw new Error(`powershell 查不到 PID=${pid}（不可用或被拒）：${String(err).slice(0, 80)}`)
  }
  const text = out.trim()
  if (!text) return null
  let parsed: unknown
  try {
    parsed = JSON.parse(text)
  } catch (err) {
    throw new Error(`ConvertTo-Json 的输出解析不了（PID=${pid}）：${String(err).slice(0, 80)}`)
  }
  const row = (Array.isArray(parsed) ? parsed[0] : parsed) as Record<string, unknown> | undefined
  if (!row || typeof row !== 'object') return null
  return {
    pid: String(row.ProcessId ?? pid),
    ppid: String(row.ParentProcessId ?? ''),
    commandLine: String(row.CommandLine ?? ''),
    created: String(row.CreationDate ?? ''),
  }
}

/** `/Date(1792694859000)/`（PowerShell 5.1 的 ConvertTo-Json 形状）或 ISO 串 → 人能读的本地时间。 */
function parseCreatedMs(value: string): number {
  const m = /\/Date\((\d+)\)\//.exec(value)
  if (m) return Number(m[1])
  const parsed = Date.parse(value)
  return Number.isNaN(parsed) ? 0 : parsed
}

function formatCreated(value: string): string {
  const ms = parseCreatedMs(value)
  if (!ms) return value || '(没量到)'
  const d = new Date(ms)
  const pad = (n: number): string => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

/** 从监听 PID 往上走的链；断链就停，`top` 是走到的那一层里最上层的**活**祖先。 */
function ancestorChain(pid: string): { rows: ProcessRow[]; top: string; stopped: string } {
  const rows: ProcessRow[] = []
  const seen = new Set<string>()
  let current = pid
  let stopped = ''
  for (let hop = 0; hop < ORPHAN_WALK_LIMIT; hop++) {
    let row: ProcessRow | null
    try {
      row = queryProcessRow(current)
    } catch (err) {
      stopped = String(err)
      break
    }
    if (!row) {
      stopped = `PID ${current} 已不在进程表里（链到此为止）`
      break
    }
    rows.push(row)
    seen.add(row.pid)
    if (!row.ppid || row.ppid === '0' || seen.has(row.ppid)) {
      stopped = row.ppid === '0' || !row.ppid ? '已到会话顶层' : `父 ${row.ppid} 已在链里（防环，停）`
      break
    }
    current = row.ppid
  }
  return { rows, top: rows.length ? rows[rows.length - 1].pid : pid, stopped }
}

/** 这一串命令行像不像 HUSH 自己起的（执行器本体，或它 spawn 的那个 uvicorn）。 */
function looksLikeHush(commandLine: string, port: number): boolean {
  const sep = '[\\\\/]'
  const executor = new RegExp(`${sep}run_human_journey\\.py`)
  const uvicorn = new RegExp(`uvicorn app\\.main:app --host 127\\.0\\.0\\.1 --port ${port}(\\s|$)`)
  return executor.test(commandLine) || uvicorn.test(commandLine)
}

/**
 * 给 `occupantSentence()` 用的那一句附加说明。**返回的字符串永远带结论出处**：
 * 量到了什么、没量到什么，都写在字里，不靠调用方补。
 */
export function orphanAdvice(port: number, pids: string[]): string {
  const verdicts: string[] = []
  for (const pid of pids) {
    let chain: { rows: ProcessRow[]; top: string; stopped: string }
    try {
      chain = ancestorChain(pid)
    } catch (err) {
      verdicts.push(`PID ${pid}：自家孤儿识别没量到（${String(err).slice(0, 100)}）—— 不据此说它不是 HUSH 的`)
      continue
    }
    if (!chain.rows.length) {
      verdicts.push(
        `PID ${pid}：自家孤儿识别没量到（ProcessId=${pid} 查不到任何一行${chain.stopped ? `：${chain.stopped}` : ''}）` +
          ` —— 不据此说它不是 HUSH 的`
      )
      continue
    }
    const owned = chain.rows.filter((row) => looksLikeHush(row.commandLine, port))
    const trail = chain.rows
      .map((row) => `    ${row.pid} ppid=${row.ppid} 建于 ${formatCreated(row.created)} :: ${row.commandLine.slice(0, 120)}`)
      .join('\n')
    if (owned.length) {
      const top = chain.rows[chain.rows.length - 1]
      const orphan = chain.rows[0]
      verdicts.push(
        `这是 HUSH 自己的孤儿后端（硬杀执行器留下的两层树，拆场代码没机会执行）：` +
          `监听 PID=${orphan.pid}（建于 ${formatCreated(orphan.created)}），最上层活祖先=${top.pid}。\n` +
          `处置命令（可直接照抄，只杀这一棵）：taskkill /T /PID ${top.pid}\n` +
          `  本机实测这条会被拒：控制台进程不带 /F 时 taskkill 只发 WM_CLOSE，回话是` +
          `「只有强制终止才能停止该进程（需 /F 选项）」—— 两处独立复现（WI-B 的 T1 孤儿、WI-E 的活体孤儿）。\n` +
          `  同一条命令的可用形状：taskkill /F /T /PID ${top.pid}（仍然只杀这一棵，不碰别的 PID）\n` +
          `进程链（Get-CimInstance 现场量的，${chain.stopped ? `链尾：${chain.stopped}` : '走到顶层'}）：\n${trail}`
      )
    } else {
      verdicts.push(
        `链上没读到 run_human_journey.py / uvicorn app.main:app --host 127.0.0.1 --port ${port} 的字样 ⇒ ` +
          `**这条不是自家孤儿**（量出来的，不是推的）。进程链：\n${trail}`
      )
    }
  }
  return verdicts.join('\n')
}

/** 给人看的那一句：谁在监听 :P（PID 来自 netstat 原样一行）+ 这是不是 HUSH 自己的孤儿。 */
export function occupantSentence(port: number): string {
  const { pids, raw } = listeningPids(port)
  if (!pids.length) {
    return `PID 取不到（netstat 不可用或没有命中行）—— 但 connect 127.0.0.1:${port} 真的成功了`
  }
  return `netstat 那一行：${raw} → 监听 :${port} 的 PID = ${pids.join(', ')}\n${orphanAdvice(port, pids)}`
}
