import { describe, expect, it } from 'vitest'
import { canVisitStep, step3Gate } from './workbenchGuards'

describe('step3Gate', () => {
  it('成功且至少一条则通过', () => {
    expect(step3Gate('ok', 1)).toBe('pass')
  })
  it('成功但零条则拦住，文案键是 empty', () => {
    expect(step3Gate('ok', 0)).toBe('blocked-empty')
  })
  it('读取失败不得当成零条', () => {
    expect(step3Gate('error', 0)).toBe('blocked-load-error')
  })
  it('仍在加载或尚未请求时不放行', () => {
    expect(step3Gate('loading', 0)).toBe('blocked-loading')
    expect(step3Gate('idle', 0)).toBe('blocked-loading')
  })
})

describe('canVisitStep', () => {
  it('第 1 步始终可进', () => {
    expect(canVisitStep(1, undefined, 'blocked-empty')).toBe(true)
  })
  it('没有项目不能进第 2、3 步', () => {
    expect(canVisitStep(2, undefined, 'pass')).toBe(false)
    expect(canVisitStep(3, undefined, 'pass')).toBe(false)
    expect(canVisitStep(2, '', 'pass')).toBe(false)
  })
  it('有项目即可进第 2 步，第 3 步必须门禁通过', () => {
    expect(canVisitStep(2, 'p1', 'blocked-empty')).toBe(true)
    expect(canVisitStep(3, 'p1', 'pass')).toBe(true)
    expect(canVisitStep(3, 'p1', 'blocked-empty')).toBe(false)
    expect(canVisitStep(3, 'p1', 'blocked-load-error')).toBe(false)
    expect(canVisitStep(3, 'p1', 'blocked-loading')).toBe(false)
  })
})
