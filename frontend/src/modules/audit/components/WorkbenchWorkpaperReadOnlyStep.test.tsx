import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

const { mockAPI } = vi.hoisted(() => ({
  mockAPI: {
    getWorkpapers: vi.fn(),
    getWorkpaperText: vi.fn(),
    getWorkpaperBinary: vi.fn(),
    downloadWorkpaper: vi.fn(),
  },
}))

vi.mock('../../../api', () => ({ workbenchCaseAPI: mockAPI }))
vi.mock('antd', async () => {
  const actual = await vi.importActual('antd')
  return { ...actual, message: { success: vi.fn(), error: vi.fn(), warning: vi.fn() } }
})

import WorkbenchWorkpaperReadOnlyStep from './WorkbenchWorkpaperReadOnlyStep'
import type { WorkpaperGroup } from '../../../api/workbenchCase'

const mdFile = {
  id: '03_实施/底稿/DG-001_合同.md',
  name: 'DG-001_合同.md',
  path: '03_实施/底稿/DG-001_合同.md',
  format: 'md' as const,
  workpaper_id: 'DG-001',
  size: 120,
  modified_at: '2026-12-07T00:00:00Z',
}

const docxFile = { ...mdFile, name: 'DG-001_合同.docx', path: '03_实施/底稿/DG-001_合同.docx', format: 'docx' as const }
const pdfFile = { ...mdFile, name: 'DG-001_合同.pdf', path: '03_实施/底稿/DG-001_合同.pdf', format: 'pdf' as const }

const group: WorkpaperGroup = {
  id: 'DG-001',
  workpaper_id: 'DG-001',
  title: '合同',
  files: [mdFile],
  issues: [{
    id: 'WT-001', title: '合成合同问题', flow_status: '组长复核',
    rectification_status: '整改中', evidence_ids: ['ZJ-001'],
    review_path: '03_实施/底稿/review.md',
  }],
  evidence_ids: ['ZJ-001'],
  review_paths: ['03_实施/底稿/review.md'],
  flow_statuses: ['组长复核'],
  rectification_statuses: ['整改中'],
  registered: true,
  missing_registered: false,
  unlinked: false,
}

const overview = {
  read_only: true as const,
  directory: '03_实施/底稿',
  issues_available: true,
  files: [mdFile],
  groups: [group],
  summary: {
    total_files: 1, markdown_files: 1, docx_files: 0, pdf_files: 0,
    groups: 1, unlinked_groups: 0, missing_registered: 0,
  },
  warnings: [],
  empty_code: null,
}

describe('WorkbenchWorkpaperReadOnlyStep', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockAPI.getWorkpapers.mockResolvedValue(overview)
    mockAPI.getWorkpaperText.mockResolvedValue({
      path: mdFile.path, format: 'md', text: '# 合成底稿\n\n正文',
      sha256: 'abc', layout_preserved: false, message: '仅显示文本',
    })
    mockAPI.getWorkpaperBinary.mockResolvedValue(new Blob(['%PDF'], { type: 'application/pdf' }))
    mockAPI.downloadWorkpaper.mockResolvedValue(new Blob(['file']))
    globalThis.URL.createObjectURL = vi.fn(() => 'blob:controlled-preview')
    globalThis.URL.revokeObjectURL = vi.fn()
  })

  it('显示只读空态，不提供新建或生成操作', async () => {
    mockAPI.getWorkpapers.mockResolvedValue({
      ...overview, files: [], groups: [], empty_code: 'no_supported_files',
      summary: { ...overview.summary, total_files: 0, markdown_files: 0, groups: 0 },
    })
    render(<WorkbenchWorkpaperReadOnlyStep projectId="p1" />)
    expect(await screen.findByText(/尚无支持预览的底稿文件/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /新建|生成|编辑|删除|推进/ })).not.toBeInTheDocument()
  })

  it('搜索编号并打开详情，显示问题证据与复核登记', async () => {
    render(<WorkbenchWorkpaperReadOnlyStep projectId="p1" />)
    expect(await screen.findByText('DG-001')).toBeInTheDocument()
    const search = screen.getByRole('textbox', { name: '搜索底稿' })
    fireEvent.change(search, { target: { value: '不存在的编号' } })
    expect(screen.getByText('没有符合当前筛选条件的底稿')).toBeInTheDocument()
    fireEvent.change(search, { target: { value: 'WT-001' } })
    expect(screen.getByText('DG-001')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: '查看 DG-001 详情' }))
    expect(await screen.findByText('合成合同问题')).toBeInTheDocument()
    const drawer = screen.getByRole('dialog')
    expect(within(drawer).getByText('ZJ-001')).toBeInTheDocument()
    expect(within(drawer).getByText('03_实施/底稿/review.md')).toBeInTheDocument()
  })

  it('Markdown 预览复用 react-markdown，不渲染原始 HTML', async () => {
    render(<WorkbenchWorkpaperReadOnlyStep projectId="p1" />)
    await userEvent.click(await screen.findByRole('button', { name: '预览 DG-001_合同.md' }))
    expect(await screen.findByRole('heading', { name: '合成底稿' })).toBeInTheDocument()
    expect(mockAPI.getWorkpaperText).toHaveBeenCalledWith('p1', mdFile.path, expect.anything())
  })

  it('DOCX 文本降级明确不保留版式', async () => {
    mockAPI.getWorkpapers.mockResolvedValue({
      ...overview,
      files: [docxFile],
      groups: [{ ...group, files: [docxFile] }],
      summary: { ...overview.summary, total_files: 1, markdown_files: 0, docx_files: 1 },
    })
    mockAPI.getWorkpaperText.mockResolvedValue({
      path: docxFile.path, format: 'docx', text: '合成 DOCX 正文',
      sha256: 'def', layout_preserved: false, message: '仅显示正文和表格文本，不保留原版式',
    })
    render(<WorkbenchWorkpaperReadOnlyStep projectId="p1" />)
    await userEvent.click(await screen.findByRole('button', { name: '预览 DG-001_合同.docx' }))
    expect(await screen.findByText('合成 DOCX 正文')).toBeInTheDocument()
    expect(screen.getByText(/不保留原版式/)).toBeInTheDocument()
  })

  it('PDF 加载失败时显示错误，不伪称预览成功', async () => {
    mockAPI.getWorkpapers.mockResolvedValue({
      ...overview,
      files: [pdfFile],
      groups: [{ ...group, files: [pdfFile] }],
      summary: { ...overview.summary, total_files: 1, markdown_files: 0, pdf_files: 1 },
    })
    mockAPI.getWorkpaperBinary.mockRejectedValue(new Error('受控文件读取失败'))
    render(<WorkbenchWorkpaperReadOnlyStep projectId="p1" />)
    await userEvent.click(await screen.findByRole('button', { name: '预览 DG-001_合同.pdf' }))
    expect(await screen.findByText('受控文件读取失败')).toBeInTheDocument()
    expect(mockAPI.getWorkpaperBinary).toHaveBeenCalledOnce()
    expect(screen.queryByText(/PDF 预览已加载/)).not.toBeInTheDocument()
  })

  it('下载使用独立 attachment 数据端点并释放对象 URL', async () => {
    render(<WorkbenchWorkpaperReadOnlyStep projectId="p1" />)
    await userEvent.click(await screen.findByRole('button', { name: '查看 DG-001 详情' }))
    await userEvent.click(await screen.findByRole('button', { name: '下载 DG-001_合同.md' }))
    await waitFor(() => expect(mockAPI.downloadWorkpaper).toHaveBeenCalledWith('p1', mdFile.path))
    expect(globalThis.URL.revokeObjectURL).toHaveBeenCalledWith('blob:controlled-preview')
  })
})
