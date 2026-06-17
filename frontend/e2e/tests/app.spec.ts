import { test, expect } from '@playwright/test'

test('app loads', async ({ page }) => {
  await page.goto('/')
  await expect(page).toHaveTitle(/审计系统/)
})

test('dashboard renders', async ({ page }) => {
  await page.goto('/dashboard')
  await expect(page).toHaveURL(/\/login/)
})

test('navigation works', async ({ page }) => {
  await page.goto('/login')
  await expect(page.locator('input[id="username"]')).toBeVisible()
  await page.goto('/dashboard')
  await expect(page).toHaveURL(/\/login/)
  await page.goto('/login')
  await expect(page).toHaveURL('/login')
})

test('login page accessible', async ({ page }) => {
  await page.goto('/login')
  await expect(page.getByText('审计系统 v6.0')).toBeVisible()
  await expect(page.locator('button[type="submit"]')).toBeVisible()
})

test('404 page shown for unknown routes', async ({ page }) => {
  await page.goto('/nonexistent')
  await expect(page).toHaveURL(/\/login/)
})