/**
 * 薄壳转发：让 `cd frontend && npx playwright test e2e/tests/x.spec.ts` 这条命令读到
 * `frontend/e2e/playwright.config.ts` 那份**真**配置。
 *
 * 为什么需要它（实测，playwright@1.60.0）：Playwright 只在 cwd 找 playwright.config.*，
 * 找不到就用默认配置（testDir = cwd、没有 globalSetup、没有 webServer）。
 * 于是那条命令会安静地跑成"浏览器连 :8000，而后端根本没人起"—— 正是 R-H25 要防的假门禁形状。
 * 真配置里的路径全部用 `__dirname` 拼绝对路径，所以 configDir 变成 frontend/ 也不会指错。
 */
export { default } from './e2e/playwright.config'
