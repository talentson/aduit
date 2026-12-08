import { describe, expect, it } from 'vitest'
import { DEFAULT_LANDING, ROUTES, SIDEBAR_MENU } from './routes'

describe('工作台默认入口', () => {
  it('WORKBENCH 与 DEFAULT_LANDING 都是 /audit/workbench', () => {
    expect(ROUTES.WORKBENCH).toBe('/audit/workbench')
    expect(DEFAULT_LANDING).toBe('/audit/workbench')
    expect(DEFAULT_LANDING).toBe(ROUTES.WORKBENCH)
  })

  it('侧栏第一项是审计工作台，仪表盘仍在且不是第一项', () => {
    expect(SIDEBAR_MENU[0]).toMatchObject({
      key: 'workbench',
      label: '审计工作台',
      path: '/audit/workbench',
    })
    const dashboard = SIDEBAR_MENU.find((item) => item.key === 'dashboard')
    expect(dashboard).toMatchObject({ label: '仪表盘', path: '/dashboard' })
    expect(SIDEBAR_MENU[0]?.key).not.toBe('dashboard')
  })
})
