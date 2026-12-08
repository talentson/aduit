import { describe, expect, it } from 'vitest'
import { parseWorkbenchStep, workbenchPath } from './workbenchUrl'

describe('parseWorkbenchStep', () => {
  it('无项目且无参数时为第 1 步', () => {
    expect(parseWorkbenchStep(null, false)).toBe(1)
  })
  it('有项目且无参数时为第 2 步', () => {
    expect(parseWorkbenchStep(null, true)).toBe(2)
  })
  it('合法参数 1/2/3 原样返回', () => {
    expect(parseWorkbenchStep('1', true)).toBe(1)
    expect(parseWorkbenchStep('2', true)).toBe(2)
    expect(parseWorkbenchStep('3', true)).toBe(3)
  })
  it('非法参数按有无项目回退到缺省步骤', () => {
    expect(parseWorkbenchStep('99', false)).toBe(1)
    expect(parseWorkbenchStep('foo', true)).toBe(2)
  })
})

describe('workbenchPath', () => {
  it('无项目时回到 /audit/workbench', () => {
    expect(workbenchPath()).toBe('/audit/workbench')
    expect(workbenchPath(undefined, 2)).toBe('/audit/workbench')
  })
  it('有项目时带上 projectId 与 step', () => {
    expect(workbenchPath('p1')).toBe('/audit/workbench/p1?step=2')
    expect(workbenchPath('p1', 1)).toBe('/audit/workbench/p1?step=1')
    expect(workbenchPath('p1', 3)).toBe('/audit/workbench/p1?step=3')
  })
})
