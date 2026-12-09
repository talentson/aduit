import { beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useAuthStore } from '../../../stores/auth'

const { mockAPI } = vi.hoisted(() => ({
  mockAPI: {
    getBinding: vi.fn(),
    getMaskedExports: vi.fn(),
    createMaskedExport: vi.fn(),
    reviewMaskedExport: vi.fn(),
    getMaskedExportPreview: vi.fn(),
    downloadMaskedExport: vi.fn(),
  },
}))

vi.mock('../../../api', () => ({ workbenchCaseAPI: mockAPI }))

import MaskedExportButton from './MaskedExportPanel'

const pendingBatch = {
  id: 'export-1',
  project_id: 'p1',
  created_by: 'other-user',
  source_path: '03_实施/证据/ZJ-001_合同.txt',
  source_sha256: 'source-hash',
  source_size: 100,
  output_sha256: 'output-hash',
  output_size: 90,
  format: 'txt',
  rule_version: 'pii-v1',
  replacement_counts: { phone: 1 },
  replacement_total: 1,
  warnings: [{ code: 'automatic_detection_limits', message: '可能漏识别上下文敏感信息' }],
  status: 'pending' as const,
  reviewed_by: null,
  reviewed_at: null,
  downloaded_at: null,
  created_at: '2026-12-08T00:00:00Z',
}

function setUser(id: string, role = 'admin') {
  useAuthStore.setState({
    user: { id, username: id, role },
    token: 'test-token',
    isAuthenticated: true,
  })
}

describe('MaskedExportPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    setUser('reviewer-1', 'reviewer')
    mockAPI.getBinding.mockResolvedValue({ project_id: 'p1', created_by: 'owner-1' })
    mockAPI.getMaskedExports.mockResolvedValue({ items: [pendingBatch], review_warning: '' })
    mockAPI.createMaskedExport.mockResolvedValue(pendingBatch)
    mockAPI.reviewMaskedExport.mockResolvedValue({ ...pendingBatch, status: 'approved', reviewed_by: 'reviewer-1' })
    mockAPI.getMaskedExportPreview.mockResolvedValue({
      id: 'export-1', format: 'txt', text: '已脱敏正文', sha256: 'output-hash',
      status: 'pending', layout_preserved: false, message: '仅供复核',
    })
    mockAPI.downloadMaskedExport.mockResolvedValue(new Blob(['masked']))
    globalThis.URL.createObjectURL = vi.fn(() => 'blob:masked')
    globalThis.URL.revokeObjectURL = vi.fn()
  })

  it('生成时提交一次性精确词，成功后清空且不保存到浏览器存储', async () => {
    const user = userEvent.setup()
    render(<MaskedExportButton projectId="p1" sourcePath={pendingBatch.source_path} sourceName="ZJ-001_合同.txt" />)
    await user.click(screen.getByRole('button', { name: '脱敏外发 ZJ-001_合同.txt' }))
    expect(await screen.findByText(/可能漏识别/)).toBeInTheDocument()

    const terms = screen.getByRole('textbox', { name: '补充精确词' })
    await user.type(terms, '张三{enter}合成单位')
    await user.click(screen.getByRole('button', { name: '生成独立脱敏副本' }))

    await waitFor(() => expect(mockAPI.createMaskedExport).toHaveBeenCalledWith(
      'p1',
      expect.objectContaining({ source_path: pendingBatch.source_path, extra_terms: ['张三', '合成单位'] }),
      expect.any(String),
    ))
    expect(screen.getByRole('textbox', { name: '补充精确词' })).toHaveValue('')
    expect(localStorage.getItem('audit-v6-auth')).not.toContain('张三')
  })

  it('生成人不能自审；他人可预览并须填写意见、勾选确认后通过', async () => {
    const user = userEvent.setup()
    mockAPI.getMaskedExports.mockResolvedValue({
      items: [{ ...pendingBatch, created_by: 'reviewer-1' }], review_warning: '',
    })
    const { rerender } = render(
      <MaskedExportButton projectId="p1" sourcePath={pendingBatch.source_path} sourceName="ZJ-001_合同.txt" />,
    )
    await user.click(screen.getByRole('button', { name: '脱敏外发 ZJ-001_合同.txt' }))
    expect(await screen.findByText(/生成人不能复核本人批次/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '通过 export-1' })).not.toBeInTheDocument()

    await act(async () => {
      setUser('reviewer-2')
      mockAPI.getBinding.mockResolvedValue({ project_id: 'p1', created_by: 'reviewer-2' })
      rerender(<MaskedExportButton projectId="p1" sourcePath={pendingBatch.source_path} sourceName="ZJ-001_合同.txt" />)
    })
    mockAPI.getMaskedExports.mockResolvedValue({ items: [pendingBatch], review_warning: '' })
    await user.click(screen.getByRole('button', { name: '刷新脱敏批次' }))

    const batch = await screen.findByTestId('masked-export-export-1')
    await user.click(within(batch).getByRole('button', { name: '预览脱敏副本 export-1' }))
    expect(await screen.findByText('已脱敏正文')).toBeInTheDocument()
    expect(mockAPI.getMaskedExportPreview).toHaveBeenCalledWith('p1', 'export-1')
    await user.click(screen.getByRole('button', { name: '返回复核列表' }))

    const approve = within(batch).getByRole('button', { name: '通过 export-1' })
    expect(approve).toBeDisabled()
    fireEvent.change(within(batch).getByRole('textbox', { name: '复核意见 export-1' }), {
      target: { value: '已逐段核对合成副本' },
    })
    await user.click(within(batch).getByRole('checkbox', { name: /已检查脱敏副本/ }))
    expect(approve).toBeEnabled()
    await user.click(approve)

    await waitFor(() => expect(mockAPI.reviewMaskedExport).toHaveBeenCalledWith('p1', 'export-1', {
      decision: 'approved', note: '已逐段核对合成副本', confirmation_checked: true,
    }))
  })

  it('非创建者的 reviewer 不显示复核操作，与案卷 ACL 保持一致', async () => {
    const user = userEvent.setup()
    render(<MaskedExportButton projectId="p1" sourcePath={pendingBatch.source_path} sourceName="ZJ-001_合同.txt" />)
    await user.click(screen.getByRole('button', { name: '脱敏外发 ZJ-001_合同.txt' }))
    const batch = await screen.findByTestId('masked-export-export-1')

    expect(await within(batch).findByText(/仅绑定创建者或管理员可访问案卷/)).toBeInTheDocument()
    expect(within(batch).queryByRole('button', { name: '通过 export-1' })).not.toBeInTheDocument()
    expect(within(batch).queryByRole('button', { name: '退回 export-1' })).not.toBeInTheDocument()
  })

  it('批准后才能下载，并明确复核不是无遗漏证明', async () => {
    const user = userEvent.setup()
    mockAPI.getMaskedExports.mockResolvedValue({
      items: [{ ...pendingBatch, status: 'approved', reviewed_by: 'reviewer-2' }],
      review_warning: '复核通过不代表无敏感信息',
    })
    render(<MaskedExportButton projectId="p1" sourcePath={pendingBatch.source_path} sourceName="ZJ-001_合同.txt" />)
    await user.click(screen.getByRole('button', { name: '脱敏外发 ZJ-001_合同.txt' }))
    const batch = await screen.findByTestId('masked-export-export-1')
    expect(within(batch).getByText('已他人复核')).toBeInTheDocument()
    await user.click(within(batch).getByRole('button', { name: '下载脱敏副本 export-1' }))
    await waitFor(() => expect(mockAPI.downloadMaskedExport).toHaveBeenCalledWith('p1', 'export-1'))
    expect(screen.getByText(/不证明.*彻底脱敏|不代表系统证明无敏感信息/)).toBeInTheDocument()
  })
})
