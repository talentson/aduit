import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { AuditProject } from '../../../types'

const { mockAuditAPI, mockWorkbenchCaseAPI } = vi.hoisted(() => ({
  mockAuditAPI: { list: vi.fn(), create: vi.fn(), get: vi.fn() },
  mockWorkbenchCaseAPI: { enterDrill: vi.fn() },
}))

vi.mock('../../../api', () => ({ auditAPI: mockAuditAPI, workbenchCaseAPI: mockWorkbenchCaseAPI }))
vi.mock('antd', async () => {
  const actual = await vi.importActual('antd')
  return { ...actual, message: { success: vi.fn(), error: vi.fn(), warning: vi.fn() } }
})

import WorkbenchProjectStep from './WorkbenchProjectStep'

const existing: AuditProject = {
  id: 'p1',
  name: '景德镇 PPP 专项',
  description: '',
  status: 'in_progress',
  document_count: 0,
  evidence_count: 0,
  created_at: '2026-11-01T00:00:00Z',
}

const WAIT = 10000

describe('WorkbenchProjectStep', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockAuditAPI.list.mockResolvedValue({ items: [existing], total: 1 })
    mockWorkbenchCaseAPI.enterDrill.mockResolvedValue({ project_id: 'drill-1' })
  })

  it('挂载时列出已有项目', async () => {
    render(<WorkbenchProjectStep onOpened={vi.fn()} />)
    expect(await screen.findByText('景德镇 PPP 专项', {}, { timeout: WAIT })).toBeInTheDocument()
    expect(mockAuditAPI.list).toHaveBeenCalled()
  })

  it('选中已有项目后进入该项目', async () => {
    const onOpened = vi.fn()
    render(<WorkbenchProjectStep onOpened={onOpened} />)
    await screen.findByText('景德镇 PPP 专项', {}, { timeout: WAIT })
    await userEvent.click(screen.getByText('景德镇 PPP 专项'))
    await userEvent.click(screen.getByRole('button', { name: /打开项目/ }))
    expect(onOpened).toHaveBeenCalledWith('p1')
  })

  it('可以新建项目并进入新项目，不弹通知书编辑器', async () => {
    const onOpened = vi.fn()
    mockAuditAPI.create.mockResolvedValue({ ...existing, id: 'p2', name: '新项目' })
    render(<WorkbenchProjectStep onOpened={onOpened} />)
    await userEvent.click(await screen.findByRole('button', { name: /新建项目/ }, { timeout: WAIT }))
    await userEvent.type(screen.getByLabelText('项目名称'), '新项目')
    await userEvent.click(screen.getByRole('button', { name: /确\s*定|创建/ }))
    await waitFor(() => expect(mockAuditAPI.create).toHaveBeenCalled())
    await waitFor(() => expect(onOpened).toHaveBeenCalledWith('p2'))
    expect(screen.queryByText('审计通知书')).not.toBeInTheDocument()
  })

  it('进入演练项目使用专用绑定入口，并直接打开准备信息', async () => {
    const onOpened = vi.fn()
    render(<WorkbenchProjectStep onOpened={onOpened} />)
    await screen.findByRole('button', { name: /进入 2026-101 演练项目/ })
    await userEvent.click(screen.getByRole('button', { name: /进入 2026-101 演练项目/ }))
    await waitFor(() => expect(mockWorkbenchCaseAPI.enterDrill).toHaveBeenCalledTimes(1))
    expect(onOpened).toHaveBeenCalledWith('drill-1', 'prepare')
    expect(mockAuditAPI.create).not.toHaveBeenCalled()
  })

  it('演练入口失败时显示错误且不打开其他项目', async () => {
    mockWorkbenchCaseAPI.enterDrill.mockRejectedValue(new Error('演练根未配置'))
    const onOpened = vi.fn()
    render(<WorkbenchProjectStep onOpened={onOpened} />)
    await userEvent.click(await screen.findByRole('button', { name: /进入 2026-101 演练项目/ }))
    expect(await screen.findByText(/演练根未配置/)).toBeInTheDocument()
    expect(onOpened).not.toHaveBeenCalled()
  })

  it('列表失败时展示可重试错误，不自动打开其他项目', async () => {
    const onOpened = vi.fn()
    mockAuditAPI.list.mockRejectedValue({ message: '加载失败' })
    render(<WorkbenchProjectStep onOpened={onOpened} />)
    expect(await screen.findByText(/加载失败/, {}, { timeout: WAIT })).toBeInTheDocument()
    expect(onOpened).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: /重试/ }))
    expect(mockAuditAPI.list).toHaveBeenCalledTimes(2)
  })
})
