import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

const { mockWorkingPaperAPI, mockForensicsAPI } = vi.hoisted(() => ({
  mockWorkingPaperAPI: {
    list: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    delete: vi.fn(),
    listEvidences: vi.fn(),
    generateFromForensics: vi.fn(),
  },
  mockForensicsAPI: { list: vi.fn() },
}))

vi.mock('../../../api', () => ({
  workingPaperAPI: mockWorkingPaperAPI,
  forensicsAPI: mockForensicsAPI,
}))

vi.mock('antd', async () => {
  const actual = await vi.importActual('antd')
  return { ...actual, message: { success: vi.fn(), error: vi.fn(), warning: vi.fn() } }
})

import WorkbenchWorkpaperStep from './WorkbenchWorkpaperStep'

const WAIT = 10000

describe('WorkbenchWorkpaperStep', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockWorkingPaperAPI.list.mockResolvedValue({ items: [], total: 0 })
    mockForensicsAPI.list.mockResolvedValue({
      items: [{ id: 'e1', project_id: 'p1', issue: '资金未及时到位', status: 'draft', created_at: '2026-11-01T00:00:00Z' }],
      total: 1,
    })
    mockWorkingPaperAPI.create.mockResolvedValue({ id: 'w1', project_id: 'p1', title: '底稿甲' })
    mockWorkingPaperAPI.generateFromForensics.mockResolvedValue({ id: 'w2', project_id: 'p1', title: '底稿乙' })
  })

  it('列出当前项目底稿和已取证，没有项目下拉', async () => {
    render(
      <WorkbenchWorkpaperStep
        projectId="p1"
        projectName="景德镇 PPP 专项"
        onDirtyChange={vi.fn()}
      />,
    )
    expect(await screen.findByText('资金未及时到位', {}, { timeout: WAIT })).toBeInTheDocument()
    expect(screen.getByText('景德镇 PPP 专项')).toBeInTheDocument()
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
    expect(mockWorkingPaperAPI.list).toHaveBeenCalledWith('p1', expect.anything())
  })

  it('可以按标题新建底稿', async () => {
    render(
      <WorkbenchWorkpaperStep
        projectId="p1"
        projectName="景德镇 PPP 专项"
        onDirtyChange={vi.fn()}
      />,
    )
    await userEvent.click(await screen.findByRole('button', { name: /新建底稿/ }, { timeout: WAIT }))
    await userEvent.type(screen.getByLabelText('标题'), '底稿甲')
    await userEvent.click(screen.getByRole('button', { name: /确\s*定|保存/ }))
    await waitFor(() =>
      expect(mockWorkingPaperAPI.create).toHaveBeenCalledWith(
        expect.objectContaining({ project_id: 'p1', title: '底稿甲' }),
        expect.anything(),
      ),
    )
  })

  it('勾选一条取证时用 generateFromForensics 生成底稿', async () => {
    render(
      <WorkbenchWorkpaperStep
        projectId="p1"
        projectName="景德镇 PPP 专项"
        onDirtyChange={vi.fn()}
      />,
    )
    await screen.findByText('资金未及时到位', {}, { timeout: WAIT })
    await userEvent.click(screen.getByRole('checkbox', { name: /资金未及时到位/ }))
    await userEvent.click(screen.getByRole('button', { name: /新建底稿|从取证生成/ }))
    await waitFor(() =>
      expect(mockWorkingPaperAPI.generateFromForensics).toHaveBeenCalledWith('e1', 'default', expect.anything()),
    )
  })
})
