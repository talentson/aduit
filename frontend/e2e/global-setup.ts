/**
 * Task 7 WI-3：由 Playwright 起/拆 HUSH 后端 —— 复用执行器的 `--serve-only`，不再发明第二种起法。
 *
 * 三条硬线（都有对应的红，见 task-7-report.md 的 WI-3/WI-4 小节）：
 *   1. 端口从 `./hush-port` 那一处供数（与 vite 的 /api 代理同一个值），起服务**之前**先现量：
 *      有人就 throw，并把 netstat 那一行的 PID 念出来（R-H25）。绝不允许"顺延到下一个空闲端口"。
 *   2. admin 口令**只**经子进程环境传（`HUSH_ADMIN_PASSWORD`，执行器在
 *      `scripts/run_human_journey.py` 的 `session_admin_password()` 读它）；
 *      `DEFAULT_ADMIN_PASSWORD` 是另一件事（`hush_server.SECRET_ENV_KEYS` 注给 uvicorn 的那个名字），
 *      两个名字不许统一。口令不写进 port-file、不写进任何文件。
 *   3. scratch 目录在**仓库外**（`port_file_refusal` 只放行仓库外路径与 `.superpowers/tmp/**`），
 *      而执行器自己那份 `.superpowers/tmp/hush-*` 归它自己拆 —— 两处目录两种所有权，
 *      本文件只创建、只删除自己建的那一个。
 */

import { spawn, type ChildProcessByStdio } from 'node:child_process'
import type { Writable } from 'node:stream'
import { existsSync, mkdtempSync, readFileSync } from 'node:fs'
import { get } from 'node:http'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { HUSH_READY_PATH, hushApiPort, isPortInUse, occupantSentence, portOfBaseUrl } from './hush-port'

const REPO_ROOT = resolve(import.meta.dirname, '..', '..')
/** 就绪预算：复制 22MB 副本库 + uvicorn 启动 + `/api/_health_ping` 答 200。实测 ~3-6s，给足。 */
const READY_TIMEOUT_MS = 180_000

export interface HushE2EState {
  port: number
  portFile: string
  dir: string
  child?: ChildProcessByStdio<Writable, null, null>
  started: boolean
}

declare global {
  // eslint-disable-next-line no-var
  var __hushE2E: HushE2EState | undefined
}

const sleep = (ms: number): Promise<void> => new Promise((r) => setTimeout(r, ms))

/** 真探针：GET `<base>/api/_health_ping` 是不是 200（连接失败就 false，继续等）。 */
function probe(url: string, timeoutMs = 3000): Promise<boolean> {
  return new Promise((resolvePromise) => {
    const req = get(url, (res) => {
      res.resume()
      resolvePromise(res.statusCode === 200)
    })
    req.setTimeout(timeoutMs, () => req.destroy())
    req.on('error', () => resolvePromise(false))
    req.on('close', () => resolvePromise(false))
  })
}

export default async function globalSetup(): Promise<void> {
  const port = hushApiPort()

  // 1) 起服务之前先现量（这一句是"不引用任何人说这里一定是空的"的那一条）。
  if (await isPortInUse(port)) {
    throw new Error(
      `端口 :${port} 已经被占用，HUSH 不起服务、也不顺延到别的空闲端口（顺延 = 悄悄换靶，` +
        `而浏览器的 /api 代理仍然指向 ${port}）。${occupantSentence(port)}。` +
        `要么把该 PID 腾出来，要么 HUSH_API_PORT=<空闲端口> 换端口 —— ` +
        `代理与 --port 由 frontend/e2e/hush-port.ts 同一处供数。`
    )
  }

  const dir = mkdtempSync(join(tmpdir(), 'hush-e2e-'))
  const portFile = join(dir, 'base_url')
  const state: HushE2EState = { port, portFile, dir, started: false }
  globalThis.__hushE2E = state
  // teardown 未必能与 setup 共享模块实例（env 是 Playwright 传状态给 worker 的正道），两处都留。
  process.env.HUSH_E2E_SCRATCH = dir
  process.env.HUSH_E2E_PORT_FILE = portFile
  process.env.HUSH_E2E_PORT = String(port)

  // 2) 口令只进子进程环境。形状照 hush_server.new_admin_password()（大写+小写+数字+特殊+长度）。
  const adminPassword = `Hush@e2e${Math.random().toString(36).slice(2, 12)}aB7`

  // 本机实测的解释器是 Windows 那一条（`.venv/Scripts/python.exe`，仓内唯一的 venv）。
  // POSIX 的 .venv/bin/python 这一支**没有在本机跑过**，只作为 HUSH_PYTHON 之外的照形状兜底。
  const py = process.env.HUSH_PYTHON
    ?? (process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')

  const officialDb = join(REPO_ROOT, 'data', 'audit.db')
  const envDisposable = (process.env.HUSH_DISPOSABLE_DB ?? '').trim().toLowerCase()
  const useDisposable =
    envDisposable === '1' || envDisposable === 'true' || envDisposable === 'yes' || !existsSync(officialDb)
  const serveArgs = [
    '-X', 'utf8', 'scripts/run_human_journey.py', '--serve-only',
    '--port-file', portFile, '--port', String(port),
  ]
  if (useDisposable) {
    serveArgs.push('--disposable-db')
    console.log(
      '[hush] 工作树没有原件库（或已设 HUSH_DISPOSABLE_DB）：使用 scratch 一次性空 sqlite，' +
        '由应用自己初始化。不会复制或打开主库 data/audit.db 作为源。',
    )
  }

  let child: ChildProcessByStdio<Writable, null, null>
  try {
    child = spawn(
      py,
      serveArgs,
      {
        cwd: REPO_ROOT,
        // stdin 留成 pipe：R-H26 —— 设计好的停止方式是 child.stdin.end()，不是信号。
        stdio: ['pipe', 'inherit', 'inherit'],
        env: { ...process.env, HUSH_ADMIN_PASSWORD: adminPassword },
      }
    )
  } catch (err) {
    throw new Error(`HUSH 的子进程都没 spawn 起来（${py}，cwd=${REPO_ROOT}）：${String(err)}`)
  }
  state.child = child

  let spawnError: Error | undefined
  child.on('error', (err) => {
    spawnError = new Error(
      `HUSH 服务进程报错（可执行文件 ${py} 不存在 / venv 没建？cwd=${REPO_ROOT}）：${err.message}`
    )
  })

  try {
    // 3) 等就绪：读 port-file → 核对端口就是钉住的那个 → 真探针答 200。
    const deadline = Date.now() + READY_TIMEOUT_MS
    for (;;) {
      if (spawnError) throw spawnError
      if (child.exitCode !== null) {
        throw new Error(
          `HUSH --serve-only 提前退出（rc=${child.exitCode}）。上面的 uvicorn/HUSH 日志就是全部现场；` +
            `被占用/起不来都不会顺延，所以这一步红得干净，不会把别的靶当自己的。`
        )
      }
      const base = existsSync(portFile) ? readFileSync(portFile, 'utf8').trim() : ''
      if (base) {
        const got = portOfBaseUrl(base)
        if (got !== port) {
          throw new Error(
            `port-file 里的 base_url 指向 :${got}，而钉住的是 :${port} —— 靶换了，` +
              `浏览器（vite 代理仍指向 ${port}）连的就不是 HUSH 起的那个服务（R-H25）。`
          )
        }
        if (await probe(`${base}${HUSH_READY_PATH}`)) {
          state.started = true
          process.env.HUSH_API_BASE = base
          process.env.HUSH_API_PORT = String(port)
          // 口令只进 env（Playwright 把 setup 之后新增的 env 传给 worker），绝不落文件。
          process.env.HUSH_ADMIN_PASSWORD = adminPassword
          console.log(`[hush] 后端就绪 ${base}（探针 ${HUSH_READY_PATH} 答 200）`)
          return
        }
      }
      if (Date.now() > deadline) {
        throw new Error(
          `${READY_TIMEOUT_MS / 1000}s 内 ${base || portFile} 的 ${HUSH_READY_PATH} 没答 200（见上方 HUSH/uvicorn 日志）`
        )
      }
      await sleep(500)
    }
  } catch (err) {
    // 起不来就别把孩子留在机器上：走同一条设计好的停止路，硬动作留给 teardown 复核。
    try {
      child.stdin?.end()
    } catch {
      /* stdin 可能已经关了；这里只负责尽力，不负责自称拆干净 */
    }
    throw err
  }
}
