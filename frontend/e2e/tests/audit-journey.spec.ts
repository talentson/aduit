/**
 * Task 7 WI-4：真浏览器主旅程（登录 → 建项目 → 在列表里真的看到它 → 截图）。
 *
 * 后端由 `frontend/e2e/global-setup.ts` 起（`run_human_journey.py --serve-only --port P`），
 * `/api` 由 vite 代理到**同一个** P（两处都从 `../hush-port` 取数）—— 所以这条绿说的
 * 是"真人用我们这台构建走通了"，不是"8000 上恰好有个服务"（R-H25）。
 *
 * 定位器全部来自本机真跑端出来的 DOM（`.superpowers/evidence/t7_ctl_login.json`、
 * `.superpowers/evidence/t7_ctl_projects.json`、
 * `.superpowers/evidence/t7_ctl_modal.json`，由临时侦察用例 `_recon.spec.ts` 留档，该文件不入库）：
 *   * 登录框是 AntD `Form.Item name=...` 的 Input，**没有跟输入框绑定的 label**
 *     （真 DOM 里唯一的 `<label>` 是「记住用户名」，`for` 为空），placeholder 才是它的名字
 *     （`用户名` / `密码`），id 是 `username` / `password`。
 *     实测（变异 M9）：`getByLabel('用户名')` 在这里**也会绿** —— Playwright 的 label 名默认是
 *     子串匹配，命中了「记住用户名」，解到的是那个 checkbox。所以用户名/密码一律 `getByPlaceholder`。
 *     钉身份的两句话形状不一样，是**故意的**：用户名用 `toHaveValue(user)`（值不是秘密，红的时候
 *     可以印）；密码**不用** `toHaveValue(pass)`，改成 `inputValue()` 之后只比长度 —— 因为口令是
 *     本轮随机的，`toHaveValue` 一红就把 `Expected: "<口令>"` 送进 stdout 与归档附件。
 *     M9 的红只发生在用户名那一句上（见下面那一段）。
 *   * AntD 的 Button 会在两个汉字之间插一个空格：登录按钮实际文本是 `登 录`、
 *     弹窗页脚是 `确 定`（`取消` 同理），所以按钮名一律 `/登\s*录/` 这种形状，
 *     照计划正文写 `{ name: /登录/ }` 会直接超时。
 *   * 新建弹窗才是 `layout="vertical"` 的真 label：`项目名称` 的 `for` 就是 `name`，
 *     所以这里 `getByLabel` 有效（同一个页面两种姿势，不能一把梭）。
 *   * 项目列表是后端真数据：`GET /api/v1/projects/` 按 `created_at desc` 排，页 10 条，
 *     页脚 `共 N 条` —— 断"总数 +1"和"那一行出现"两件事，创建静默失败就红。
 *   * 创建成功后产品会**自动**弹出"审计通知书"编辑弹窗（`Projects.tsx` 的设计动作），
 *     人要点"稍后再填"才回到列表 —— 旅程跟着点，不绕过界面。
 */
import { existsSync, mkdirSync, statSync } from 'node:fs'
import { resolve } from 'node:path'
import { expect, test } from '@playwright/test'
import { hushApiPort } from '../hush-port'

const FRONT = process.env.HUSH_FRONT_BASE ?? 'http://localhost:5173'
const ARTIFACTS = resolve(import.meta.dirname, '..', 'artifacts')

/** 页脚那句 `共 N 条` 里的 N（AntD 分页的 showTotal 文案，`Projects.tsx` 里写死的形状）。 */
async function totalOfProjectsPage(page: import('@playwright/test').Page): Promise<number> {
  const text = await page.getByText(/共\s*\d+\s*条/).first().innerText()
  const n = /共\s*(\d+)\s*条/.exec(text)
  expect(n, `页脚没端出「共 N 条」，实读：${JSON.stringify(text)}`).not.toBeNull()
  return Number(n![1])
}

test('审计员能真的登录、真的建项目、真的在列表里看到它', async ({ page }) => {
  test.setTimeout(180_000)
  const user = process.env.HUSH_ADMIN_USERNAME ?? 'admin'
  const pass = process.env.HUSH_ADMIN_PASSWORD

  // 0) 配对自证：globalSetup 起了谁、vite 代理指向谁、这条路是不是同一个端口（R-H25）。
  expect(pass, 'HUSH_ADMIN_PASSWORD 必须由 globalSetup 经 env 注入（不落任何文件）').toBeTruthy()
  const base = process.env.HUSH_API_BASE
  expect(base, 'HUSH_API_BASE 必须由 globalSetup 写好（没它就不知道连的是谁）').toBeTruthy()
  expect(new URL(base as string).port, `后端端口与 hush-port 供的数不是同一个：${base}`).toBe(
    String(hushApiPort())
  )
  // 浏览器侧真的能顺着 vite 的 /api 代理摸到那个探针 —— 这就是"配对"的可观测量。
  const proxied = await page.request.get(`${FRONT}/api/_health_ping`)
  expect(proxied.status(), '经 vite 代理的最外层探针必须 200（不是就说明浏览器的 /api 到不了 HUSH）').toBe(200)

  // 1) 登录（真人姿势：填两个框、点提交，不做任何 API 侧的取巧）。
  await page.goto(`${FRONT}/login`)
  await expect(page.getByPlaceholder('用户名')).toBeVisible()
  await expect(page.getByPlaceholder('密码')).toBeVisible()
  await page.getByPlaceholder('用户名').fill(user)
  await page.getByPlaceholder('密码').fill(pass as string)
  // 这两句把"定位器指的是谁"变成可判据的：`getByLabel('用户名')` 在本机也会**绿**
  // （它子串命中了「记住用户名」那个 label，解到的是记住我那个 checkbox），
  // 但 checkbox 装不下 `admin` 这个值 —— 变异 M9 就是靠这一句红的（身份判据就压在这一句上）。
  await expect(page.getByPlaceholder('用户名')).toHaveValue(user)
  // 密码那一句**故意不用** `toHaveValue(pass)`：它红的时候逐字打印 `Expected: "<口令>"`，
  // 等于把本轮随机 admin 口令送进 stdout 与归档附件（同仓 Python 侧为同一约束专门写了
  // `_boot_scrub_secrets`）。换形状：`inputValue()` 取实际值，**只比长度** —— 失败信息里只有
  // 两个数字。强度没降：`inputValue()` 对非 input 元素自己抛（定位器解错照样红），而"装的是不是
  // 那一串"由紧接着的登录结果判（口令不对就停在 /login，下面两句必红）。身份判据仍由上面
  // 用户名那一句承担 —— M9 的红只发生在那里。
  const passBox = page.getByPlaceholder('密码')
  const passFilled = await passBox.inputValue()
  expect(passFilled.length, '密码框里必须真的装着注入的那串口令（只核长度，红时不印口令）').toBe(
    (pass as string).length
  )
  await page.getByRole('button', { name: /登\s*录/ }).click()
  await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 })
  expect(page.url(), '登录成功后应该离开 /login').toContain('/audit/workbench')

  // 2) 项目页真的读到后端数据（不是空表、不是骨架）。
  await page.goto(`${FRONT}/audit/projects`)
  const totalBefore = await totalOfProjectsPage(page)
  await expect(page.getByRole('row').filter({ hasText: /分析/ }).first()).toBeVisible({ timeout: 30_000 })

  // 3) 建一个项目：名字带时间戳，同一个副本库上不会撞。
  const name = `HUSH 浏览器项目 ${new Date().toISOString().slice(5, 19).replace(/[-T:]/g, '')}`
  await page.getByRole('button', { name: /新建项目/ }).click()
  const modal = page.getByRole('dialog', { name: /新建审计项目/ })
  await expect(modal).toBeVisible()
  await modal.getByLabel('项目名称').fill(name)
  await modal.getByLabel('被审计单位/对象').fill('HUSH 浏览器旅程：XX区财政局')
  await modal.getByRole('button', { name: /确\s*定/ }).click()

  // 4) 产品的下一个动作是自动弹"审计通知书"编辑器（Projects.tsx 的设计），人点"稍后再填"回列表。
  //    显式 15s：产品不弹编辑器是**界面事实**，不该烧满 test.setTimeout(180_000) 才红
  //    （变异 M7 在 22d91d1 上就是这么烧掉 3 分钟的，见 mut_M7_playwright.log 的 180000ms exceeded）。
  await page.getByRole('button', { name: /稍后再填/ }).click({ timeout: 15_000 })

  // 5) 真的出现在列表里 —— 两件事各断一次：那一行在、总数比刚才多 1。
  const row = page.getByRole('row').filter({ hasText: name })
  await expect(row).toHaveCount(1, { timeout: 30_000 })
  await expect(row.first()).toBeVisible()
  expect(await totalOfProjectsPage(page), `新建之后总数应当 +1（起点 ${totalBefore}）`).toBe(totalBefore + 1)

  // 6) 留证：截图只写路径 + md5 进报告，不贴进正文（R-H27）。
  mkdirSync(ARTIFACTS, { recursive: true })
  const shot = resolve(ARTIFACTS, 'audit-journey-projects.png')
  await page.screenshot({ path: shot, fullPage: true })
  expect(existsSync(shot), `截图必须真落盘：${shot}`).toBe(true)
  expect(statSync(shot).size, '0 字节的截图等于没留证').toBeGreaterThan(10_000)
})
