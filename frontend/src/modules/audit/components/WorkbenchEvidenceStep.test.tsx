import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { EvidenceOverview, EvidenceRecord } from '../../../api/workbenchCase'

const { mockWorkbenchCaseAPI } = vi.hoisted(() => ({
  mockWorkbenchCaseAPI: { getEvidence: vi.fn() },
}))

vi.mock('../../../api', () => ({ workbenchCaseAPI: mockWorkbenchCaseAPI }))

import WorkbenchEvidenceStep from './WorkbenchEvidenceStep'

function evidence(overrides: Partial<EvidenceRecord> = {}): EvidenceRecord {
  return {
    row_number: 2,
    id: 'ZJ-001',
    name: '施工合同及补充协议',
    category: '书证',
    attachment_type: 'PDF',
    purpose: '证明合同价款及结算约定',
    completeness: '完整',
    relevance: '针对招投标与合同管理',
    obtained_at: '2026-12-06',
    workpaper_id: 'DG-001',
    issue_ids: ['WT-001'],
    issues: [{
      id: 'WT-001', title: '合成合同问题', status: 'found',
      item_ids: ['SX-001'], workpaper_id: 'DG-001',
    }],
    items: [{
      id: 'SX-001', name: '招投标与合同管理核查', status: 'found',
      responsible: '演练组长', completion_status: '进行中',
    }],
    file: {
      status: 'present', source: 'registered',
      path: '03_实施/证据/ZJ-001_合同.pdf',
    },
    values: {},
    ...overrides,
  }
}

function overview(overrides: Partial<EvidenceOverview> = {}): EvidenceOverview {
  const records = overrides.records ?? [evidence()]
  return {
    read_only: true,
    stage: '实施',
    ledger_present: true,
    fields: ['证据编号', '证据名称', '文件路径'],
    records,
    summary: {
      total: records.length,
      file_present: records.filter((r) => r.file.status === 'present').length,
      file_missing: 0,
      file_unregistered: 0,
      file_ambiguous: 0,
      file_unsafe: 0,
      file_not_file: 0,
      file_unreadable: 0,
      unresolved_issue_links: 0,
      unresolved_item_links: 0,
      completeness_missing: 0,
    },
    warnings: [],
    empty_code: null,
    ...overrides,
  }
}

describe('WorkbenchEvidenceStep', () => {
  beforeEach(() => vi.clearAllMocks())

  it('准备阶段空台账明确不表示证据缺失，且没有写操作按钮', async () => {
    mockWorkbenchCaseAPI.getEvidence.mockResolvedValue(overview({
      stage: '准备',
      records: [],
      summary: {
        total: 0, file_present: 0, file_missing: 0, file_unregistered: 0,
        file_ambiguous: 0, file_unsafe: 0, file_not_file: 0, file_unreadable: 0,
        unresolved_issue_links: 0, unresolved_item_links: 0, completeness_missing: 0,
      },
      empty_code: 'preparation_empty',
    }))
    render(<WorkbenchEvidenceStep projectId="p1" />)

    expect(await screen.findByText('当前处于准备阶段，证据台账为空不等于证据缺失。')).toBeInTheDocument()
    expect(screen.getByText('暂无证据记录')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /新增证据|上传|保存|编辑/ })).not.toBeInTheDocument()
    expect(mockWorkbenchCaseAPI.getEvidence).toHaveBeenCalledWith('p1', expect.anything())
  })

  it('关键词过滤编号、名称和证明事项，并可清空筛选', async () => {
    const other = evidence({
      id: 'ZJ-002', row_number: 3, name: '记账凭证', purpose: '证明付款金额',
      issue_ids: [], issues: [], items: [], file: { status: 'unregistered', source: 'none' },
    })
    mockWorkbenchCaseAPI.getEvidence.mockResolvedValue(overview({ records: [evidence(), other] }))
    const user = userEvent.setup()
    render(<WorkbenchEvidenceStep projectId="p1" />)

    expect(await screen.findByText('施工合同及补充协议')).toBeInTheDocument()
    expect(screen.getByText('记账凭证')).toBeInTheDocument()
    await user.type(screen.getByRole('textbox', { name: '搜索证据' }), '付款金额')

    await waitFor(() => expect(screen.queryByText('施工合同及补充协议')).not.toBeInTheDocument())
    expect(screen.getByText('记账凭证')).toBeInTheDocument()
    expect(screen.getByText('显示 1 / 2 条')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: '清空筛选' }))
    expect(await screen.findByText('施工合同及补充协议')).toBeInTheDocument()
  })

  it('详情展示关联事项和安全文件状态，点击事项可筛选', async () => {
    const missingIssue = evidence({
      id: 'ZJ-003',
      issue_ids: ['WT-404'],
      issues: [{ id: 'WT-404', title: '', status: 'missing', item_ids: [] }],
      items: [],
      file: { status: 'unsafe', source: 'registered' },
    })
    mockWorkbenchCaseAPI.getEvidence.mockResolvedValue(overview({ records: [evidence(), missingIssue] }))
    const user = userEvent.setup()
    render(<WorkbenchEvidenceStep projectId="p1" />)

    const rows = await screen.findAllByRole('row')
    const targetRow = rows.find((row) => within(row).queryByText('ZJ-001'))
    expect(targetRow).toBeDefined()
    await user.click(within(targetRow as HTMLElement).getByRole('button', { name: '查看 ZJ-001 详情' }))

    const drawer = await screen.findByRole('dialog', { name: '证据详情 ZJ-001' })
    expect(within(drawer).getByText('合成合同问题')).toBeInTheDocument()
    expect(within(drawer).getByText('招投标与合同管理核查')).toBeInTheDocument()
    expect(within(drawer).getByText('03_实施/证据/ZJ-001_合同.pdf')).toBeInTheDocument()
    await user.click(within(drawer).getByRole('button', { name: '按事项 SX-001 筛选' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(screen.getByText('显示 1 / 2 条')).toBeInTheDocument()
    expect(screen.queryByText('ZJ-003')).not.toBeInTheDocument()
  })

  it('读取失败显示原因和重试，不把失败伪装成空台账', async () => {
    mockWorkbenchCaseAPI.getEvidence.mockRejectedValue(new Error('证据台账无法读取'))
    const user = userEvent.setup()
    render(<WorkbenchEvidenceStep projectId="p1" />)

    expect(await screen.findByText('证据清单读取失败')).toBeInTheDocument()
    expect(screen.getByText(/证据台账无法读取/)).toBeInTheDocument()
    expect(screen.queryByText('暂无证据记录')).not.toBeInTheDocument()

    mockWorkbenchCaseAPI.getEvidence.mockResolvedValue(overview())
    await user.click(screen.getByRole('button', { name: '重新读取证据台账' }))
    expect(await screen.findByText('施工合同及补充协议')).toBeInTheDocument()
    expect(mockWorkbenchCaseAPI.getEvidence).toHaveBeenCalledTimes(2)
  })
})
