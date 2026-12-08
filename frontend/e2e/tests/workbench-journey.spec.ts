import { expect, test } from '@playwright/test'
import { hushApiPort } from '../hush-port'

const FRONT = process.env.HUSH_FRONT_BASE ?? 'http://localhost:5173'

test('登录后在工作台连续完成开项目、取证、写底稿', async ({ page }) => {
  test.setTimeout(180_000)
  const user = process.env.HUSH_ADMIN_USERNAME ?? 'admin'
  const pass = process.env.HUSH_ADMIN_PASSWORD
  expect(pass, 'HUSH_ADMIN_PASSWORD 必须由 globalSetup 经 env 注入（不落任何文件）').toBeTruthy()
  const base = process.env.HUSH_API_BASE
  expect(base, 'HUSH_API_BASE 必须由 globalSetup 写好').toBeTruthy()
  expect(new URL(base as string).port).toBe(String(hushApiPort()))
  const proxied = await page.request.get(`${FRONT}/api/_health_ping`)
  expect(proxied.status()).toBe(200)

  // useUpdateCheck 在首屏 3s 后会打 /release/check-update；前端 APP_VERSION=7.0.0
  // 时后端若报告 7.1.0，会弹出「发现新版本」遮罩，拦住新建项目。
  // 在本会话写入「刚刚检查过」，让钩子跳过这次检查（与一小时内已检查过的真实用户相同），
  // 不改产品更新语义，也不放宽后面的断言。
  await page.addInitScript(() => {
    window.localStorage.setItem('last_update_check_time', String(Date.now()))
  })
  await page.goto(`${FRONT}/login`)
  await page.getByPlaceholder('用户名').fill(user)
  await page.getByPlaceholder('密码').fill(pass as string)
  const passFilled = await page.getByPlaceholder('密码').inputValue()
  expect(passFilled.length).toBe((pass as string).length)
  await page.getByRole('button', { name: /登\s*录/ }).click()
  await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 })
  await expect(page).toHaveURL(/\/audit\/workbench/)

  await expect(page.getByText('审计工作台').first()).toBeVisible()
  const name = `工作台项目 ${new Date().toISOString().slice(5, 19).replace(/[-T:]/g, '')}`
  await page.getByRole('button', { name: /新建项目/ }).click()
  await page.getByLabel('项目名称').fill(name)
  await page.getByRole('button', { name: /确\s*定|创建/ }).click()
  await expect(page).toHaveURL(/\/audit\/workbench\/.+[?&]step=2/, { timeout: 30_000 })
  await expect(page.getByText(name).first()).toBeVisible()
  await expect(page.getByTestId('workbench-step-forensics')).toBeVisible()

  await page.getByRole('button', { name: /新建|新增取证/ }).click()
  await page.getByLabel(/问题|事项/).fill('工作台旅程取证')
  await page.getByRole('button', { name: /确\s*定|保存/ }).click()
  await expect(page.getByText('工作台旅程取证')).toBeVisible({ timeout: 30_000 })

  await page.getByRole('button', { name: '下一步' }).click()
  await expect(page).toHaveURL(/[?&]step=3/)
  await expect(page.getByTestId('workbench-step-workpaper')).toBeVisible()

  await page.getByRole('button', { name: /新建底稿/ }).click()
  await page.getByLabel('标题').fill('工作台旅程底稿')
  await page.getByRole('button', { name: /确\s*定|保存/ }).click()
  await expect(page.getByText('工作台旅程底稿')).toBeVisible({ timeout: 30_000 })
  await expect(page).toHaveURL(/\/audit\/workbench\//)
  await page.reload()
  await expect(page).toHaveURL(/\/audit\/workbench\/.+[?&]step=3/)
  await expect(page.getByText('工作台旅程底稿')).toBeVisible()
  await expect(page.getByText(name).first()).toBeVisible()
})
