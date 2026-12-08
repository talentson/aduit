import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

const { api } = vi.hoisted(() => ({
  api: {
    getLatestGate: vi.fn(),
    runPreparationGates: vi.fn(),
    acceptWarning: vi.fn(),
  },
}))
vi.mock('../../../api', () => ({ workbenchCaseAPI: api }))

import PreparationGatePanel from './PreparationGatePanel'

const warning = {
  level: 'WARN' as const,
  code: 'TEST_WARN',
  message: '合成 WARN',
  ref: '合成位置',
  fix: '合成修复建议',
  fingerprint: 'fp-1',
}

function gate(overrides: Record<string, unknown> = {}) {
  return {
    executed: true,
    fresh: true,
    scope: { project_code: '2026-101', stage: '准备', source: 'db' },
    errors: 0,
    warnings: 1,
    findings: [warning],
    report_path: '_系统/日志/合成报告.md',
    report_sha256: 'abc',
    index_sha256: null,
    exit_code: 1,
    can_advance: false,
    acceptances: [],
    ...overrides,
  }
}

describe('PreparationGatePanel', () => {
  beforeEach(() => vi.clearAllMocks())

  it('检查异常显示未通过，不使用空 findings 冒充零问题', async () => {
    api.getLatestGate.mockResolvedValue({ executed: false, findings: [], acceptances: [], can_advance: false })
    api.runPreparationGates.mockRejectedValue(new Error('门禁进程失败'))
    render(<PreparationGatePanel projectId="p1" onGateChange={vi.fn()} />)
    await screen.findByText(/尚无已执行/)
    await userEvent.click(screen.getByRole('button', { name: /重新运行准备门禁/ }))
    expect(await screen.findByText('门禁未完成，不能视为通过')).toBeInTheDocument()
    expect(screen.getByText('门禁进程失败')).toBeInTheDocument()
  })

  it('WARN 未接受时阻止推进，接受理由和指纹提交到后端', async () => {
    const onGateChange = vi.fn()
    api.getLatestGate.mockResolvedValue(gate())
    api.acceptWarning.mockResolvedValue({
      acceptance: { fingerprint: 'fp-1', code: 'TEST_WARN', reason: '已核对', actor: 'tester', accepted_at: 'now' },
      gate: gate({
        can_advance: true,
        acceptances: [{ fingerprint: 'fp-1', code: 'TEST_WARN', reason: '已核对', actor: 'tester', accepted_at: 'now' }],
      }),
    })
    render(<PreparationGatePanel projectId="p1" onGateChange={onGateChange} />)
    expect(await screen.findByText('尚不满足进入实施条件')).toBeInTheDocument()

    await userEvent.type(screen.getByPlaceholderText(/逐项填写/), '已核对该合成 WARN，暂缓处理')
    await userEvent.click(screen.getByRole('button', { name: /确认接受此 WARN/ }))
    await waitForApi()
    expect(api.acceptWarning).toHaveBeenCalledWith('p1', 'fp-1', '已核对该合成 WARN，暂缓处理')
    expect(await screen.findByText('技术上可进入实施')).toBeInTheDocument()
    expect(onGateChange).toHaveBeenLastCalledWith(expect.objectContaining({ can_advance: true }))
  })

  it('ERROR 行不提供接受按钮，也不显示可推进', async () => {
    api.getLatestGate.mockResolvedValue(gate({
      errors: 1,
      warnings: 0,
      findings: [{ ...warning, level: 'ERROR', code: 'TEST_ERROR' }],
      exit_code: 2,
    }))
    render(<PreparationGatePanel projectId="p1" onGateChange={vi.fn()} />)
    expect(await screen.findByText('ERROR 1')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /确认接受此 WARN/ })).not.toBeInTheDocument()
    expect(screen.getByText('尚不满足进入实施条件')).toBeInTheDocument()
  })
})

async function waitForApi() {
  const { waitFor } = await import('@testing-library/react')
  await waitFor(() => expect(api.acceptWarning).toHaveBeenCalledTimes(1))
}
