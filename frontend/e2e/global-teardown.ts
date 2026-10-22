/**
 * Task 7 WI-3：拆场（R-H26 的那条设计好的路，顺序不许换）。
 *
 *   1. `child.stdin.end()` —— 执行器 `_wait_for_stdin_close()` 等的就是这个，**不是信号**；
 *      Windows 上 `child.kill('SIGTERM')` 对 uvicorn 子树不等价于优雅拆场（正文那段就是这么写的，已改）。
 *   2. 等 `exit`，带显式超时；超时才 `kill()`，并把"我不得不硬杀"打进最终错误里（不是静默兜底）。
 *   3. 验证该端口上**没有监听残留**（R-H29 的外部保证那一步）：还在监听就 throw，并打印 netstat 的 PID。
 *   4. 删掉 globalSetup 自己建的那个仓库外目录 —— 执行器自己那份 `.superpowers/tmp/hush-*` 归它自己拆，
 *      两处目录两种所有权，这里只准删自己建的那一个。
 *
 * 第 3 步的判据形状（故意只拆直接 child 就会红）由 Python 侧常驻回归承担：
 * tests/test_hush_server.py 的 `test_shutdown_is_loud_when_only_the_direct_child_was_reaped`
 * 与 `harvest_tree=False` 那一条 —— 变异 M4/M5 的当场红见 task-7-report.md。
 */

import { existsSync, rmSync } from 'node:fs'
import { resolve } from 'node:path'
import { hushApiPort, isPortInUse, occupantSentence } from './hush-port'
import type { HushE2EState } from './global-setup'

const REPO_ROOT = resolve(import.meta.dirname, '..', '..')
/** 优雅拆场的等待上限：执行器那边 shutdown 的 grace 是 20s，再加 scratch 删除的 15s 窗口。 */
const EXIT_TIMEOUT_MS = 90_000

export default async function globalTeardown(): Promise<void> {
  // env 回退分支（WI-E 顺手收的 Minor f）：`started` 以前硬写 true，那是"没量过就说量过"的形状 ——
  // 这条分支拿不到 child，它**不可能**知道服务起没起起来；能知道的只有 port-file 在不在。
  // 所以 started 由 port-file 是否存在派生；dir 为空不再静默泄漏（见下面第 4 步那一段）。
  const fallbackPortFile = process.env.HUSH_E2E_PORT_FILE
  const state: HushE2EState | undefined =
    globalThis.__hushE2E ??
    (fallbackPortFile
      ? {
          port: Number(process.env.HUSH_E2E_PORT ?? hushApiPort()),
          portFile: fallbackPortFile,
          dir: process.env.HUSH_E2E_SCRATCH ?? '',
          started: existsSync(fallbackPortFile),
        }
      : undefined)

  if (!state) {
    console.log('[hush] teardown：globalSetup 没建过任何东西（没起服务），本轮无场可拆')
    return
  }

  const port = state.port
  const problems: string[] = []
  const child = state.child

  // 1 → 2：关 stdin，等退出；等不到才硬杀，并把这件事说出来。
  if (child) {
    if (child.stdin && !child.stdin.destroyed) child.stdin.end()
    const exited = await new Promise<boolean>((resolvePromise) => {
      if (child.exitCode !== null) return resolvePromise(true)
      const timer = setTimeout(() => resolvePromise(false), EXIT_TIMEOUT_MS)
      child.once('exit', () => {
        clearTimeout(timer)
        resolvePromise(true)
      })
    })
    if (!exited) {
      problems.push(
        `我不得不硬杀：HUSH（pid=${child.pid}）在 stdin 关闭后 ${EXIT_TIMEOUT_MS / 1000}s 内没退出，` +
          `已发出 kill —— 这不是优雅拆场，执行器那条"stdin 关闭即拆场"的路今天没走通，必须查`
      )
      child.kill()
      await new Promise<void>((resolvePromise) => {
        if (child.exitCode !== null) return resolvePromise()
        child.once('exit', () => resolvePromise())
        setTimeout(resolvePromise, 10_000)
      })
    }
    // I-1 的契约：serve-only 的**退出码就是拆场结论码**（0=拆场干净，非 0=stdout 那一行点名了坏项）。
    // 所以这里读 rc、不去 parse 那行中文 —— 读码是设计，解析文案是漂移。
    // WI-B：判 rc 之前必须先确认真的量到了一个**数字** rc。`child.kill()` 之后 `exitCode` 是 `null`，
    // 而 `null !== 0` 成立 —— 那会追加一条「HUSH 自己报拆场不干净（rc=null）：见 stdout 那一行
    // “# HUSH 拆场结论: …”」，可硬杀那一刻执行器根本没机会印结论行，等于指控一个不存在的东西
    // （`22d91d1` 那一版真印过，旧 `T1_playwright.log` 里还留着那句）。
    // 硬杀那一支只留「我不得不硬杀」+ 端口残留复核，rc 的话不说了。
    if (state.started && typeof child.exitCode === 'number' && child.exitCode !== 0) {
      problems.push(
        `HUSH 自己报拆场不干净（rc=${child.exitCode}）：见 stdout 那一行「# HUSH 拆场结论: …」点名的项`
      )
    }
  } else {
    console.log('[hush] teardown：拿不到 child（globalSetup 在 spawn 之前就红了），跳过 stdin 那一步')
  }

  // 3：残留监听必须响亮 —— 这一句是唯一的外部保证（R-H29）。
  if (await isPortInUse(port)) {
    problems.push(`拆场后 :${port} 仍有进程在监听。${occupantSentence(port)}`)
  }

  // 4：只删自己建的那一个（仓库外的 mkdtemp 目录），而且必须真的删掉。
  if (state.dir) {
    const dir = resolve(state.dir)
    if (dir === REPO_ROOT || dir.startsWith(REPO_ROOT + '\\') || dir.startsWith(REPO_ROOT + '/')) {
      problems.push(`teardown 差点删掉仓库里的路径 ${dir} —— 拒删（执行器自己那份 scratch 归它自己拆）`)
    } else if (existsSync(dir)) {
      try {
        rmSync(dir, { recursive: true, force: true })
        if (existsSync(dir)) problems.push(`scratch 目录还在：${dir}`)
      } catch (err) {
        problems.push(`scratch 目录删不掉：${dir} —— ${String(err)}`)
      }
    }
  } else if (!state.child) {
    // env 回退分支走到这里而 dir 是空串：globalSetup 建过目录（HUSH_E2E_PORT_FILE 都在），
    // 但 HUSH_E2E_SCRATCH 没传过来 ⇒ 谁建的谁没删，这是**目录泄漏**，必须说出来而不是静默跳过
    // （评审 Minor f：原来这里 `if (state.dir)` 为假就直接走到"拆场干净"）。
    problems.push(
      `拿不到 globalSetup 建的 scratch 目录（env 回退分支里 HUSH_E2E_SCRATCH 是空的）—— ` +
        `那个 mkdtemp 目录没人删，泄漏在系统临时目录之下；不装作拆干净了`
    )
  }

  if (problems.length) {
    throw new Error(`HUSH 拆场结论：${problems.join(' ; ')}`)
  }
  console.log(`[hush] 拆场干净：:${port} 已无人监听，scratch ${state.dir || '(没建)'} 已删`)
}
