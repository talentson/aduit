import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import type { AuditProject } from '../../../types'

const { mockAuditAPI, mockForensicsAPI, mockWorkbenchCaseAPI, mockSetCurrentProject } = vi.hoisted(() => ({
  mockAuditAPI: {
    get: vi.fn(),
    list: vi.fn(),
    create: vi.fn(),
  },
  mockWorkbenchCaseAPI: {
    getBinding: vi.fn(),
    enterDrill: vi.fn(),
    getPreparation: vi.fn(),
    getEvidence: vi.fn(),
    savePreparation: vi.fn(),
    getLatestGate: vi.fn(),
    runPreparationGates: vi.fn(),
    acceptWarning: vi.fn(),
    renderPreparationDocuments: vi.fn(),
    downloadPreparationDocument: vi.fn(),
  },
  mockForensicsAPI: {
    list: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    delete: vi.fn(),
    review: vi.fn(),
    confirm: vi.fn(),
    reject: vi.fn(),
    generateLegalProvisions: vi.fn(),
    aiGenerate: vi.fn(),
  },
  mockSetCurrentProject: vi.fn(),
}))

const mockForensicsList = mockForensicsAPI.list

vi.mock('../../../api', () => ({
  auditAPI: mockAuditAPI,
  workbenchCaseAPI: mockWorkbenchCaseAPI,
  forensicsAPI: mockForensicsAPI,
  workingPaperAPI: { list: vi.fn(), create: vi.fn(), update: vi.fn(), delete: vi.fn(), listEvidences: vi.fn(), generateFromForensics: vi.fn() },
}))

vi.mock('../../../stores/audit', () => ({
  useAuditStore: (selector?: (s: { setCurrentProject: typeof mockSetCurrentProject }) => unknown) => {
    const state = { setCurrentProject: mockSetCurrentProject, currentProject: null, projects: [], loading: false, error: null }
    return selector ? selector(state) : state
  },
}))

vi.mock('antd', async () => {
  const actual = await vi.importActual('antd')
  return { ...actual, message: { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() } }
})

import Workbench from './Workbench'

const project: AuditProject = {
  id: 'p1',
  name: '景德镇 PPP 专项',
  description: '',
  status: 'in_progress',
  workflow_stage: 'analysis',
  document_count: 0,
  evidence_count: 1,
  created_at: '2026-11-01T00:00:00Z',
}

const WAIT = 10000

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/audit/workbench" element={<Workbench />} />
        <Route path="/audit/workbench/:projectId" element={<Workbench />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('Workbench 壳', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockAuditAPI.get.mockResolvedValue(project)
    mockAuditAPI.list.mockResolvedValue({ items: [project], total: 1 })
    mockWorkbenchCaseAPI.getBinding.mockRejectedValue(
      Object.assign(new Error('尚未绑定'), { status: 404 }),
    )
    mockWorkbenchCaseAPI.getPreparation.mockResolvedValue({
      values: {}, suggested_values: {}, sources: {}, groups: [], required_fields: [],
      version: 1, file_hashes: {}, warnings: [],
    })
    mockWorkbenchCaseAPI.getEvidence.mockResolvedValue({
      read_only: true, stage: '准备', ledger_present: true, fields: [], records: [],
      summary: {
        total: 0, file_present: 0, file_missing: 0, file_unregistered: 0,
        file_ambiguous: 0, file_unsafe: 0, file_not_file: 0, file_unreadable: 0,
        unresolved_issue_links: 0, unresolved_item_links: 0, completeness_missing: 0,
      },
      warnings: [], empty_code: 'preparation_empty',
    })
    mockWorkbenchCaseAPI.getLatestGate.mockResolvedValue({
      executed: false, findings: [], acceptances: [], can_advance: false,
      errors: 0, warnings: 0, exit_code: null, report_path: null,
      report_sha256: null, index_sha256: null,
      scope: { project_code: '2026-101', stage: '准备', source: 'db' },
    })
    mockForensicsAPI.list.mockResolvedValue({ items: [], total: 0 })
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('无项目时停在第 1 步，不能直接看到第 2、3 步内容', async () => {
    renderAt('/audit/workbench')
    expect(await screen.findByTestId('workbench-step-project', {}, { timeout: WAIT })).toBeInTheDocument()
    expect(screen.queryByTestId('workbench-step-forensics')).not.toBeInTheDocument()
    expect(screen.queryByTestId('workbench-step-workpaper')).not.toBeInTheDocument()
  })

  it('无项目却访问 step=2 时回到第 1 步', async () => {
    renderAt('/audit/workbench?step=2')
    expect(await screen.findByTestId('workbench-step-project', {}, { timeout: WAIT })).toBeInTheDocument()
    expect(screen.queryByTestId('workbench-step-forensics')).not.toBeInTheDocument()
  })

  it('有效项目进入第 2 步，显示项目名且没有项目下拉', async () => {
    renderAt('/audit/workbench/p1?step=2')
    expect(await screen.findByTestId('workbench-step-forensics', {}, { timeout: WAIT })).toBeInTheDocument()
    expect(screen.getByText('景德镇 PPP 专项')).toBeInTheDocument()
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
    expect(mockAuditAPI.get).toHaveBeenCalled()
    expect(mockSetCurrentProject).toHaveBeenCalledWith(expect.objectContaining({ id: 'p1' }))
  })

  it('项目无效时回到第 1 步并说明原因，不改选其他项目', async () => {
    mockAuditAPI.get.mockRejectedValue({ message: '项目不存在' })
    renderAt('/audit/workbench/missing?step=2')
    expect(await screen.findByTestId('workbench-step-project', {}, { timeout: WAIT })).toBeInTheDocument()
    expect(await screen.findByText(/项目不存在|无权访问|无效/, {}, { timeout: WAIT })).toBeInTheDocument()
    expect(mockSetCurrentProject).not.toHaveBeenCalledWith(expect.objectContaining({ id: 'p1' }))
    expect(screen.queryByTestId('workbench-step-forensics')).not.toBeInTheDocument()
  })

  it('取证列表失败时停留在当前项目并显示失败原因，不改选其他项目', async () => {
    mockForensicsAPI.list.mockRejectedValue({ message: '取证列表读取失败' })
    renderAt('/audit/workbench/p1?step=2')
    expect(await screen.findByTestId('workbench-step-forensics', {}, { timeout: WAIT })).toBeInTheDocument()
    expect(await screen.findByText(/取证列表读取失败/, {}, { timeout: WAIT })).toBeInTheDocument()
    expect(screen.queryByText('没有取证')).not.toBeInTheDocument()
    expect(screen.getByText('景德镇 PPP 专项')).toBeInTheDocument()
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
    expect(mockSetCurrentProject).toHaveBeenCalledWith(expect.objectContaining({ id: 'p1' }))
    expect(screen.queryByTestId('workbench-step-project')).not.toBeInTheDocument()
    await waitFor(() => expect(mockForensicsAPI.list).toHaveBeenCalledWith('p1', expect.anything()))
  })

  it('没有取证时点下一步仍停在第 2 步，并提示需要先取证', async () => {
    mockForensicsList.mockResolvedValue({ items: [], total: 0 })
    renderAt('/audit/workbench/p1?step=2')
    await screen.findByTestId('workbench-step-forensics', {}, { timeout: WAIT })
    await userEvent.click(screen.getByRole('button', { name: '下一步' }))
    expect(screen.getByTestId('workbench-step-forensics')).toBeInTheDocument()
    expect(screen.queryByTestId('workbench-step-workpaper')).not.toBeInTheDocument()
    expect(screen.getByText(/还没有取证|至少.*一条取证/)).toBeInTheDocument()
  })

  it('取证列表读取失败时不能进入第 3 步，且文案不是只有「没有取证」', async () => {
    mockForensicsList.mockRejectedValue({ message: '取证列表读取失败' })
    renderAt('/audit/workbench/p1?step=2')
    await screen.findByTestId('workbench-step-forensics', {}, { timeout: WAIT })
    await userEvent.click(screen.getByRole('button', { name: '下一步' }))
    expect(screen.queryByTestId('workbench-step-workpaper')).not.toBeInTheDocument()
    expect(screen.getAllByText(/读取失败/).length).toBeGreaterThan(0)
    expect(screen.queryByText(/^没有取证$/)).not.toBeInTheDocument()
  })

  it('地址栏直接打开 step=3 但尚无取证时回到第 2 步并提示', async () => {
    mockForensicsList.mockResolvedValue({ items: [], total: 0 })
    renderAt('/audit/workbench/p1?step=3')
    expect(await screen.findByTestId('workbench-step-forensics', {}, { timeout: WAIT })).toBeInTheDocument()
    expect(screen.queryByTestId('workbench-step-workpaper')).not.toBeInTheDocument()
  })

  it('新建项目成功后直接进入第 2 步，不清出未保存确认', async () => {
    vi.stubGlobal('confirm', vi.fn(() => false))
    mockAuditAPI.create.mockResolvedValue({
      ...project,
      id: 'p2',
      name: '工作台新建项目',
    })
    mockAuditAPI.get.mockImplementation(async (id: string) => (
      id === 'p2' ? { ...project, id: 'p2', name: '工作台新建项目' } : project
    ))
    mockForensicsAPI.list.mockResolvedValue({ items: [], total: 0 })
    renderAt('/audit/workbench')
    await screen.findByTestId('workbench-step-project', {}, { timeout: WAIT })
    await userEvent.click(await screen.findByRole('button', { name: /新建项目/ }, { timeout: WAIT }))
    await userEvent.type(screen.getByLabelText('项目名称'), '工作台新建项目')
    await userEvent.click(screen.getByRole('button', { name: /确\s*定|创建/ }))
    expect(await screen.findByTestId('workbench-step-forensics', {}, { timeout: WAIT })).toBeInTheDocument()
    expect(screen.getByText('工作台新建项目')).toBeInTheDocument()
    expect(window.confirm).not.toHaveBeenCalled()
  })

  it('绑定项目显示准备步骤，且不调用旧平台取证列表', async () => {
    mockWorkbenchCaseAPI.getBinding.mockResolvedValue({ project_id: 'p1', version: 1 })
    renderAt('/audit/workbench/p1?step=prepare')
    expect(await screen.findByTestId('workbench-step-preparation', {}, { timeout: WAIT })).toBeInTheDocument()
    expect(mockForensicsAPI.list).not.toHaveBeenCalled()
    expect(screen.getByText('准备信息')).toBeInTheDocument()
  })

  it('绑定项目未通过准备门禁时，直接访问取证 URL 仍回到准备页', async () => {
    mockWorkbenchCaseAPI.getBinding.mockResolvedValue({ project_id: 'p1', version: 1 })
    renderAt('/audit/workbench/p1?step=2')
    expect(await screen.findByTestId('workbench-step-preparation', {}, { timeout: WAIT })).toBeInTheDocument()
    expect(screen.queryByTestId('workbench-case-forensics-placeholder')).not.toBeInTheDocument()
  })

  it('绑定查询失败时不降级到旧平台取证，也不伪装成未绑定', async () => {
    mockWorkbenchCaseAPI.getBinding.mockRejectedValue(
      Object.assign(new Error('案卷权限校验失败'), { status: 403 }),
    )
    renderAt('/audit/workbench/p1?step=2')
    expect(await screen.findByText(/案卷权限校验失败/, {}, { timeout: WAIT })).toBeInTheDocument()
    expect(screen.queryByTestId('workbench-step-forensics')).not.toBeInTheDocument()
    expect(mockForensicsAPI.list).not.toHaveBeenCalled()
  })

  it('绑定项目通过准备门禁后，第 2 步显示案卷证据只读清单，不调用旧平台取证', async () => {
    mockWorkbenchCaseAPI.getBinding.mockResolvedValue({ project_id: 'p1', version: 1 })
    mockWorkbenchCaseAPI.getLatestGate.mockResolvedValue({
      executed: true, findings: [], acceptances: [], can_advance: true,
      errors: 0, warnings: 0, exit_code: 0, report_path: 'gate.md',
      report_sha256: 'abc', index_sha256: null,
      scope: { project_code: '2026-101', stage: '准备', source: 'db' },
    })
    renderAt('/audit/workbench/p1?step=2')

    expect(await screen.findByTestId('workbench-case-evidence', {}, { timeout: WAIT })).toBeInTheDocument()
    expect(await screen.findByText('当前处于准备阶段，证据台账为空不等于证据缺失。')).toBeInTheDocument()
    expect(mockWorkbenchCaseAPI.getEvidence).toHaveBeenCalledWith('p1', expect.anything())
    expect(mockForensicsAPI.list).not.toHaveBeenCalled()
  })

  it('第 2 步有未保存内容时取消离开则仍停在第 2 步', async () => {
    vi.stubGlobal('confirm', vi.fn(() => false))
    renderAt('/audit/workbench/p1?step=2')
    await screen.findByTestId('workbench-step-forensics', {}, { timeout: WAIT })
    await userEvent.click(await screen.findByRole('button', { name: /新建|新增取证/ }, { timeout: WAIT }))
    await userEvent.click(screen.getByRole('button', { name: '上一步' }))
    expect(screen.getByTestId('workbench-step-forensics')).toBeInTheDocument()
    expect(screen.queryByTestId('workbench-step-project')).not.toBeInTheDocument()
    expect(window.confirm).toHaveBeenCalledWith('当前步骤有未保存的内容，确定要离开吗？')
  })
})
