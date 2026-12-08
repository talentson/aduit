import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

const { mockForensicsAPI, mockMessage } = vi.hoisted(() => ({
  mockForensicsAPI: {
    list: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    delete: vi.fn(),
  },
  mockMessage: { success: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

vi.mock('../../../api', () => ({
  forensicsAPI: mockForensicsAPI,
  auditAPI: { list: vi.fn(), get: vi.fn() },
}))

vi.mock('antd', async () => {
  const actual = await vi.importActual('antd')
  return { ...actual, message: mockMessage }
})

import WorkbenchForensicsStep from './WorkbenchForensicsStep'

const WAIT = 10000
const ev = {
  id: 'e1',
  project_id: 'p1',
  issue: '资金未及时到位',
  status: 'draft',
  created_at: '2026-11-01T00:00:00Z',
}

describe('WorkbenchForensicsStep', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockForensicsAPI.list.mockResolvedValue({ items: [ev], total: 1 })
  })

  it('只加载锁定项目的取证，并显示项目名，没有项目下拉', async () => {
    const onEvidenceState = vi.fn()
    render(
      <WorkbenchForensicsStep
        projectId="p1"
        projectName="景德镇 PPP 专项"
        onEvidenceState={onEvidenceState}
        onDirtyChange={vi.fn()}
      />,
    )
    expect(await screen.findByText('资金未及时到位', {}, { timeout: WAIT })).toBeInTheDocument()
    expect(screen.getByText('景德镇 PPP 专项')).toBeInTheDocument()
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
    expect(mockForensicsAPI.list).toHaveBeenCalledWith('p1', expect.anything())
    await waitFor(() => expect(onEvidenceState).toHaveBeenCalledWith('ok', 1))
  })

  it('列表失败时回传 error 而不是零条，并允许重试', async () => {
    const onEvidenceState = vi.fn()
    mockForensicsAPI.list.mockRejectedValue({ message: '取证列表读取失败' })
    render(
      <WorkbenchForensicsStep
        projectId="p1"
        projectName="景德镇 PPP 专项"
        onEvidenceState={onEvidenceState}
        onDirtyChange={vi.fn()}
      />,
    )
    expect(await screen.findByText(/取证列表读取失败/, {}, { timeout: WAIT })).toBeInTheDocument()
    await waitFor(() => expect(onEvidenceState).toHaveBeenCalledWith('error', expect.any(Number)))
    expect(onEvidenceState).not.toHaveBeenCalledWith('ok', 0)
    await userEvent.click(screen.getByRole('button', { name: /重试/ }))
    expect(mockForensicsAPI.list).toHaveBeenCalledTimes(2)
  })

  it('创建失败时保留表单并提示，不更换 projectId', async () => {
    mockForensicsAPI.list.mockResolvedValue({ items: [], total: 0 })
    mockForensicsAPI.create.mockRejectedValue({ message: '创建失败' })
    render(
      <WorkbenchForensicsStep
        projectId="p1"
        projectName="景德镇 PPP 专项"
        onEvidenceState={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )
    await userEvent.click(await screen.findByRole('button', { name: /新建|新增取证/ }, { timeout: WAIT }))
    await userEvent.type(screen.getByLabelText(/问题|issue|事项/), '一条新取证')
    await userEvent.click(screen.getByRole('button', { name: /确\s*定|保存/ }))
    expect(await screen.findByText(/创建失败/, {}, { timeout: WAIT })).toBeInTheDocument()
    expect(screen.getByDisplayValue('一条新取证')).toBeInTheDocument()
    expect(mockForensicsAPI.create).toHaveBeenCalledWith('p1', expect.objectContaining({ issue: '一条新取证' }), expect.anything())
  })
})
