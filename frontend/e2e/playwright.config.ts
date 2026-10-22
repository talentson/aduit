import { chromium, defineConfig } from '@playwright/test'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { hushApiPort } from './hush-port'

/**
 * Task 7：后端由 globalSetup/globalTeardown 起与拆（复用 `run_human_journey.py --serve-only`），
 * webServer 仍然只管 vite。顺序是 Playwright 自己定的：plugin setup（webServer → vite）
 * **排在 globalSetups 之前**（实测 1.60.0 的 runner/index.js `createGlobalSetupTasks`），
 * 所以 vite 读到的端口只能来自 `./hush-port` 那一处供数 + shell 里的 HUSH_API_PORT。
 *
 * 路径一律用 `import.meta.dirname` 拼绝对路径，不写 './tests'：
 * 实测 `cd frontend && npx playwright test e2e/tests/x.spec.ts` 找不到配置文件时会用**默认配置**
 * （testDir = cwd，globalSetup 完全不跑 = 后端没人起，R-H25 那条假门禁原地复活）。
 * 现在 frontend/playwright.config.ts 是一份转发的薄壳，而 configDir 会变成 frontend/，
 * 相对路径就会指错 —— 绝对路径让同一份配置在两种跑法下都对。
 */
/**
 * 浏览器怎么选（本机实测，2026-10-23）：
 * `@playwright/test` / `playwright` / `playwright-core` 都是 1.60.0，它要的是
 * `chromium_headless_shell-1223`；而 `%LOCALAPPDATA%\ms-playwright` 实际只有
 * `chromium-1243` / `chromium_headless_shell-1243`（属于**另一个** Playwright 版本的构建号），
 * 启动就红：`Executable doesn't exist at ...\chromium_headless_shell-1223\...exe`。
 * 本机没有 Google Chrome（`C:/Program Files/Google/Chrome/Application/chrome.exe` 不存在），
 * 有 Edge（`C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe` 存在）。
 * 所以：自带 chromium 在就用它（别的机器/以后装了就对得上）；不在就退到**官方支持的**
 * `channel: 'msedge'`（用已装的 Edge，不下载、不新增依赖）；两者都不在就**不静默退**，
 * 让 Playwright 自己报"没装浏览器"。`HUSH_PW_CHANNEL` 可以显式覆盖。
 */
function resolveChannel(): string | undefined {
  const forced = process.env.HUSH_PW_CHANNEL
  if (forced) return forced
  const bundled = chromium.executablePath()
  if (existsSync(bundled)) return undefined
  const edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
  if (process.platform === 'win32' && existsSync(edge)) {
    console.log(`[hush] 自带 chromium 不在盘上（期望 ${bundled}），改用已安装的 Edge（channel: msedge）`)
    return 'msedge'
  }
  console.log(`[hush] 自带 chromium 与 Edge 都不在盘上 —— 不静默换，让 Playwright 报缺浏览器`)
  return undefined
}

export default defineConfig({
  testDir: resolve(import.meta.dirname, 'tests'),
  timeout: 30000,
  globalSetup: resolve(import.meta.dirname, 'global-setup'),
  globalTeardown: resolve(import.meta.dirname, 'global-teardown'),
  outputDir: resolve(import.meta.dirname, 'test-results'),
  use: {
    baseURL: 'http://localhost:5173',
    headless: true,
    channel: resolveChannel(),
    viewport: { width: 1280, height: 720 },
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
  },
  webServer: {
    command: 'npm run dev',
    port: 5173,
    reuseExistingServer: true,
  },
  // 端口来自唯一供数点；这里只是把它念出来（非法值在 hushApiPort() 里就会抛）。
  metadata: { hushApiPort: hushApiPort() },
})
