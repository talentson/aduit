import { beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

const { mockWorkbenchCaseAPI, documentPanelState } = vi.hoisted(() => ({
  mockWorkbenchCaseAPI: {
    getPreparation: vi.fn(),
    preflightPreparation: vi.fn(),
    savePreparation: vi.fn(),
    getLatestGate: vi.fn(),
    runPreparationGates: vi.fn(),
    acceptWarning: vi.fn(),
    renderPreparationDocuments: vi.fn(),
    downloadPreparationDocument: vi.fn(),
  },
  documentPanelState: { notifyHashes: undefined as ((hashes: Record<string, string>) => void) | undefined },
}))

vi.mock('../../../api', () => ({ workbenchCaseAPI: mockWorkbenchCaseAPI }))
vi.mock('./PreparationDocumentsPanel', () => ({
  default: ({ onHashesChange }: { onHashesChange: (hashes: Record<string, string>) => void }) => {
    documentPanelState.notifyHashes = onHashesChange
    return <div>文书面板测试替身</div>
  },
}))
vi.mock('antd', async () => {
  const actual = await vi.importActual('antd')
  return { ...actual, message: { success: vi.fn(), error: vi.fn(), warning: vi.fn() } }
})

import WorkbenchPreparationStep from './WorkbenchPreparationStep'

const preparation = {
  values: { project_name: '合成项目', entry_date: '2026-12-15' },
  suggested_values: { project_name: '合成建议项目', entry_date: '2026-12-16' },
  suggested_source: 'server_draft',
  sources: {
    project_name: [{ kind: 'card', location: '00_项目信息.md' }],
    entry_date: [{ kind: 'ledger', location: '项目台账' }],
  },
  groups: [
    {
      key: 'basic',
      label: '项目与范围',
      fields: [
        { key: 'project_name', label: '项目名称', value_type: 'text', required: true, readonly: false },
        { key: 'entry_date', label: '进点日', value_type: 'date', required: true, readonly: false },
      ],
    },
  ],
  required_fields: ['project_name', 'entry_date'],
  version: 3,
  file_hashes: { '00_项目信息.md': 'hash-a' },
  warnings: [],
}

function rejectedWithData(message: string, data: Record<string, unknown>) {
  return Promise.reject(Object.assign(new Error(message), { status: 409, data }))
}

describe('WorkbenchPreparationStep', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockWorkbenchCaseAPI.getPreparation.mockResolvedValue(preparation)
    mockWorkbenchCaseAPI.preflightPreparation.mockResolvedValue({
      mode: 'read_only', status: 'ready', can_save: true,
      summary: { blocker_count: 0, manual_count: 0, notice_count: 0, auto_fixable_blocker_count: 0 },
      checks: {}, blockers: [], manual: [], notices: [], next_action: '可保存',
    })
    mockWorkbenchCaseAPI.savePreparation.mockResolvedValue({
      ...preparation,
      version: 4,
      changed_files: ['00_项目信息.md'],
      recovery: null,
    })
    mockWorkbenchCaseAPI.getLatestGate.mockResolvedValue({
      executed: false, findings: [], acceptances: [], can_advance: false,
      errors: 0, warnings: 0, exit_code: null, report_path: null,
      report_sha256: null, index_sha256: null,
      scope: { project_code: '2026-101', stage: '准备', source: 'db' },
    })
  })

  it('从案卷恢复值、显示来源，并携带版本和文件哈希保存', async () => {
    const onDirtyChange = vi.fn()
    render(<WorkbenchPreparationStep projectId="p1" onDirtyChange={onDirtyChange} />)

    const name = await screen.findByLabelText('项目名称')
    await waitFor(() => expect(name).toHaveValue('合成项目'))
    expect(screen.getAllByText(/项目卡/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/项目台账/).length).toBeGreaterThan(0)

    await userEvent.clear(name)
    await userEvent.type(name, '合成修改项目')
    expect(onDirtyChange).toHaveBeenLastCalledWith(true)
    await userEvent.click(screen.getByRole('button', { name: /保存准备信息/ }))

    await waitFor(() => expect(mockWorkbenchCaseAPI.savePreparation).toHaveBeenCalled())
    const [projectId, body, options] = mockWorkbenchCaseAPI.savePreparation.mock.calls[0] as [string, { values: Record<string, string>; expected_version: number; base_hashes: Record<string, string | null> }, { idempotencyKey: string }]
    expect(projectId).toBe('p1')
    expect(body.values).toMatchObject({ project_name: '合成修改项目', entry_date: '2026-12-15' })
    expect(body.expected_version).toBe(3)
    expect(body.base_hashes).toEqual({ '00_项目信息.md': 'hash-a' })
    expect(options.idempotencyKey).toBeTruthy()
    expect(onDirtyChange).toHaveBeenLastCalledWith(false)
  })

  it('父组件重渲染产生新回调时不重新加载并覆盖输入', async () => {
    const firstCallback = vi.fn()
    const { rerender } = render(<WorkbenchPreparationStep projectId="p1" onDirtyChange={firstCallback} />)
    const name = await screen.findByLabelText('项目名称')
    await userEvent.type(name, '正在输入')
    rerender(<WorkbenchPreparationStep projectId="p1" onDirtyChange={vi.fn()} />)
    expect(screen.getByLabelText('项目名称')).toHaveValue('合成项目正在输入')
    expect(mockWorkbenchCaseAPI.getPreparation).toHaveBeenCalledTimes(1)
  })

  it('填入已批准演练初稿只改表单，不自动写案卷', async () => {
    render(<WorkbenchPreparationStep projectId="p1" onDirtyChange={vi.fn()} />)
    await screen.findByLabelText('项目名称')

    await userEvent.click(screen.getByRole('button', { name: /填入已批准演练初稿/ }))
    expect(screen.getByLabelText('项目名称')).toHaveValue('合成建议项目')
    expect(mockWorkbenchCaseAPI.savePreparation).not.toHaveBeenCalled()
    expect(screen.getByText(/尚未保存/)).toBeInTheDocument()
  })

  it('字段错误定位到具体字段，不显示保存成功', async () => {
    mockWorkbenchCaseAPI.savePreparation.mockRejectedValue(
      Object.assign(new Error('日期校验失败'), {
        status: 422,
        data: {
          code: 'validation_failed',
          errors: [{ field: 'entry_date', code: 'DATE_ORDER', message: '进点日必须晚于成文日期' }],
        },
      }),
    )
    render(<WorkbenchPreparationStep projectId="p1" onDirtyChange={vi.fn()} />)
    await screen.findByLabelText('项目名称')

    await userEvent.click(screen.getByRole('button', { name: /保存准备信息/ }))
    expect(await screen.findByText('进点日必须晚于成文日期')).toBeInTheDocument()
    expect(screen.queryByText(/准备信息已保存/)).not.toBeInTheDocument()
  })

  it('只读预检展示阶段和事项指引，但不调用保存', async () => {
    mockWorkbenchCaseAPI.preflightPreparation.mockResolvedValue({
      mode: 'read_only', status: 'blocked', can_save: false,
      summary: { blocker_count: 2, manual_count: 0, notice_count: 0, auto_fixable_blocker_count: 0 },
      checks: { ledger_database_created: false },
      blockers: [
        {
          code: 'STAGE_MISMATCH', category: 'business_stage', severity: 'blocker',
          field: 'stage', action: '当前不在准备阶段，请进入当前阶段处理。',
          auto_fixable: false, requires_human: true,
        },
        {
          code: 'ITEM_SET_MISMATCH', category: 'item_set', severity: 'blocker',
          field: 'group_leader', action: '请人工核对 SX-001 至 SX-012；系统不会自动重编号。',
          auto_fixable: false, requires_human: true,
        },
      ],
      manual: [], notices: [], next_action: '先处理阻断项，再重新预检。',
    })
    render(<WorkbenchPreparationStep projectId="p1" onDirtyChange={vi.fn()} />)
    await screen.findByLabelText('项目名称')

    await userEvent.click(screen.getByRole('button', { name: /只读兼容预检/ }))

    expect(await screen.findByText(/只读预检发现阻断项/)).toBeInTheDocument()
    expect(screen.getByText(/STAGE_MISMATCH/)).toBeInTheDocument()
    expect(screen.getByText(/ITEM_SET_MISMATCH/)).toBeInTheDocument()
    expect(screen.getByText(/系统不会自动重编号/)).toBeInTheDocument()
    expect(mockWorkbenchCaseAPI.preflightPreparation).toHaveBeenCalledWith('p1', {
      values: preparation.values,
      base_hashes: preparation.file_hashes,
    })
    expect(mockWorkbenchCaseAPI.savePreparation).not.toHaveBeenCalled()
  })

  it('预检字段问题可展开分组并聚焦，外部问题不提供字段定位', async () => {
    const scrollIntoView = vi.fn()
    Element.prototype.scrollIntoView = scrollIntoView
    mockWorkbenchCaseAPI.preflightPreparation.mockResolvedValue({
      mode: 'read_only', status: 'blocked', can_save: false,
      summary: { blocker_count: 2, manual_count: 0, notice_count: 0, auto_fixable_blocker_count: 0 },
      checks: {}, blockers: [
        {
          code: 'REQUIRED', original_code: 'REQUIRED', category: 'validation', severity: 'blocker',
          field: 'entry_date', action: '请补齐进点日。', auto_fixable: false, requires_human: true,
        },
        {
          code: 'STAGE_MISMATCH', category: 'business_stage', severity: 'blocker',
          field: 'stage', action: '请先处理阶段。', auto_fixable: false, requires_human: true,
        },
      ], manual: [], notices: [], next_action: '先处理阻断项。',
    })
    mockWorkbenchCaseAPI.getPreparation.mockResolvedValue({
      ...preparation,
      groups: [
        {
          key: 'basic', label: '项目与范围',
          fields: [{ key: 'project_name', label: '项目名称', value_type: 'text', required: true, readonly: false }],
        },
        {
          key: 'dates', label: '日期安排',
          fields: [{ key: 'entry_date', label: '进点日', value_type: 'date', required: true, readonly: false }],
        },
      ],
    })
    render(<WorkbenchPreparationStep projectId="p1" onDirtyChange={vi.fn()} />)
    await screen.findByLabelText('项目名称')
    const dateGroupHeader = screen.getByRole('button', { name: /日期安排/ })
    fireEvent.click(dateGroupHeader)
    await waitFor(() => expect(dateGroupHeader).toHaveAttribute('aria-expanded', 'false'))

    fireEvent.click(screen.getByRole('button', { name: /只读兼容预检/ }))
    const locate = await screen.findByRole('button', { name: '定位到进点日' })
    expect(screen.queryByRole('button', { name: '定位到阶段' })).not.toBeInTheDocument()

    fireEvent.click(locate)

    await waitFor(() => expect(dateGroupHeader).toHaveAttribute('aria-expanded', 'true'))
    await waitFor(() => expect(screen.getByLabelText('进点日')).toHaveFocus())
    expect(scrollIntoView).toHaveBeenCalled()
    expect(mockWorkbenchCaseAPI.savePreparation).not.toHaveBeenCalled()
  })

  it('表单修改后保留预检报告但明确标记已过期', async () => {
    render(<WorkbenchPreparationStep projectId="p1" onDirtyChange={vi.fn()} />)
    const name = await screen.findByLabelText('项目名称')
    await userEvent.click(screen.getByRole('button', { name: /只读兼容预检/ }))
    expect(await screen.findByText(/只读预检通过，尚未保存/)).toBeInTheDocument()

    await userEvent.type(name, '已修改')

    expect(screen.getByTestId('preparation-preflight-stale')).toHaveTextContent(/报告已过期/)
    expect(screen.getByText(/修改后请重新预检/)).toBeInTheDocument()
    expect(screen.getByText(/只读预检通过，尚未保存/)).toBeInTheDocument()
  })

  it('文书哈希变化后旧预检报告也标记过期', async () => {
    render(<WorkbenchPreparationStep projectId="p1" onDirtyChange={vi.fn()} />)
    await screen.findByLabelText('项目名称')
    fireEvent.click(screen.getByRole('button', { name: /只读兼容预检/ }))
    expect(await screen.findByText(/只读预检通过，尚未保存/)).toBeInTheDocument()

    act(() => documentPanelState.notifyHashes?.({ '00_项目信息.md': 'hash-b' }))

    expect(await screen.findByTestId('preparation-preflight-stale')).toHaveTextContent(/文书哈希/)
  })

  it('可保存但需人工补充时明确提示尚未保存', async () => {
    mockWorkbenchCaseAPI.preflightPreparation.mockResolvedValue({
      mode: 'read_only', status: 'ready_with_warnings', can_save: true,
      summary: { blocker_count: 0, manual_count: 1, notice_count: 0, auto_fixable_blocker_count: 0 },
      checks: {}, blockers: [],
      manual: [{
        code: 'MANUAL_CONFIRMATION_REQUIRED', category: 'manual_confirmation', severity: 'warning',
        field: 'network_confirmation_date', action: '请人工补充日期；该值未视为已保存。',
        auto_fixable: false, requires_human: true,
      }],
      notices: [], next_action: '可返回准备表单保存。',
    })
    render(<WorkbenchPreparationStep projectId="p1" onDirtyChange={vi.fn()} />)
    await screen.findByLabelText('项目名称')

    await userEvent.click(screen.getByRole('button', { name: /只读兼容预检/ }))

    expect(await screen.findByText(/只读预检通过，尚未保存/)).toBeInTheDocument()
    expect(screen.getByText(/network_confirmation_date/)).toBeInTheDocument()
    expect(screen.getByText(/该值未视为已保存/)).toBeInTheDocument()
    expect(mockWorkbenchCaseAPI.savePreparation).not.toHaveBeenCalled()
  })

  it('必填项为空时仍提交只读预检以展示完整结构问题', async () => {
    const incomplete = {
      ...preparation,
      values: { project_name: '', entry_date: '' },
      required_fields: ['project_name', 'entry_date'],
    }
    mockWorkbenchCaseAPI.getPreparation.mockResolvedValue(incomplete)
    mockWorkbenchCaseAPI.preflightPreparation.mockResolvedValue({
      mode: 'read_only', status: 'blocked', can_save: false,
      summary: { blocker_count: 1, manual_count: 0, notice_count: 0, auto_fixable_blocker_count: 0 },
      checks: {}, blockers: [{
        code: 'ITEM_SET_MISMATCH', category: 'item_set', severity: 'blocker',
        action: '先人工核对事项编号。', auto_fixable: false, requires_human: true,
      }], manual: [], notices: [], next_action: '先处理阻断项。',
    })
    render(<WorkbenchPreparationStep projectId="p1" onDirtyChange={vi.fn()} />)
    await screen.findByLabelText('项目名称')

    await userEvent.click(screen.getByRole('button', { name: /只读兼容预检/ }))

    expect(await screen.findByText(/ITEM_SET_MISMATCH/)).toBeInTheDocument()
    expect(mockWorkbenchCaseAPI.preflightPreparation).toHaveBeenCalledWith('p1', {
      values: { project_name: '', entry_date: '' },
      base_hashes: incomplete.file_hashes,
    })
    expect(mockWorkbenchCaseAPI.savePreparation).not.toHaveBeenCalled()
  })

  it('保存后显示旧模板人工补充警告，不把未写入日期当作成功', async () => {
    mockWorkbenchCaseAPI.savePreparation.mockResolvedValue({
      ...preparation,
      version: 4,
      changed_files: ['00_项目信息.md'],
      recovery: { status: 'complete' },
      values: { ...preparation.values, network_confirmation_date: '' },
      warnings: [{
        field: 'network_confirmation_date',
        code: 'MANUAL_CONFIRMATION_REQUIRED',
        message: '旧模板联网授权行没有明确的日期位置；确认日期未写入，请人工补充。',
      }],
    })
    render(<WorkbenchPreparationStep projectId="p1" onDirtyChange={vi.fn()} />)
    await screen.findByLabelText('项目名称')

    await userEvent.click(screen.getByRole('button', { name: /保存准备信息/ }))

    expect(await screen.findByText(/确认日期未写入/)).toBeInTheDocument()
    expect(screen.getByText(/已映射字段/)).toBeInTheDocument()
    expect(screen.queryByText(/尚未生成或核验 DOCX/)).not.toBeInTheDocument()
  })

  it('旧版精简保存响应不会清空当前分组、来源和必填字段元数据', async () => {
    const legacyResponse: Record<string, unknown> = {
      ...preparation,
      version: 4,
      changed_files: ['00_项目信息.md'],
      recovery: null,
    }
    for (const key of ['groups', 'sources', 'required_fields']) delete legacyResponse[key]
    mockWorkbenchCaseAPI.savePreparation.mockResolvedValue(legacyResponse)
    render(<WorkbenchPreparationStep projectId="p1" onDirtyChange={vi.fn()} />)
    await screen.findByLabelText('项目名称')

    fireEvent.click(screen.getByRole('button', { name: /保存准备信息/ }))

    expect(await screen.findByText(/准备信息已保存/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /项目与范围/ })).toBeInTheDocument()
    expect(screen.getAllByText(/项目卡/).length).toBeGreaterThan(0)
    expect(screen.getByLabelText('项目名称')).toBeRequired()
  })

  it('部分字段未持久化时回读案卷值，并明确提示和定位未保存字段', async () => {
    Element.prototype.scrollIntoView = vi.fn()
    mockWorkbenchCaseAPI.savePreparation.mockResolvedValue({
      ...preparation,
      version: 4,
      changed_files: ['00_项目信息.md'],
      recovery: null,
      values: { ...preparation.values, entry_date: '' },
      unpersisted_fields: ['entry_date'],
      warnings: [],
    })
    render(<WorkbenchPreparationStep projectId="p1" onDirtyChange={vi.fn()} />)
    const date = await screen.findByLabelText('进点日')
    await waitFor(() => expect(date).toHaveValue('2026-12-15'))

    fireEvent.click(screen.getByRole('button', { name: /保存准备信息/ }))

    expect(await screen.findByText('本次有 1 项未保存到案卷')).toBeInTheDocument()
    expect(screen.getByText(/已保存可写入字段/)).toBeInTheDocument()
    expect(date).toHaveValue('')
    expect(screen.getByText('本次填写未在案卷中恢复，当前显示案卷值；请核对映射或人工补充。')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '进点日' }))
    await waitFor(() => expect(date).toHaveFocus())

    fireEvent.click(screen.getByRole('button', { name: /重新读取案卷/ }))
    await waitFor(() => expect(mockWorkbenchCaseAPI.getPreparation).toHaveBeenCalledTimes(2))
    expect(screen.queryByText('本次有 1 项未保存到案卷')).not.toBeInTheDocument()
  })

  it('版本或文件冲突时保留输入，只有显式重载才接受外部值', async () => {
    mockWorkbenchCaseAPI.savePreparation.mockImplementationOnce(() =>
      rejectedWithData('文件已被外部修改', {
        code: 'file_changed',
        version: 4,
        file_hashes: { '00_项目信息.md': 'hash-b' },
      }),
    )
    render(<WorkbenchPreparationStep projectId="p1" onDirtyChange={vi.fn()} />)
    const name = await screen.findByLabelText('项目名称')
    await userEvent.clear(name)
    await userEvent.type(name, '尚未保存的修改')
    await userEvent.click(screen.getByRole('button', { name: /保存准备信息/ }))

    expect(await screen.findByText(/文件已被外部修改/)).toBeInTheDocument()
    expect(screen.getByLabelText('项目名称')).toHaveValue('尚未保存的修改')
    expect(mockWorkbenchCaseAPI.getPreparation).toHaveBeenCalledTimes(1)

    await userEvent.click(screen.getByRole('button', { name: /载入当前案卷值/ }))
    await waitFor(() => expect(mockWorkbenchCaseAPI.getPreparation).toHaveBeenCalledTimes(2))
    expect(screen.getByLabelText('项目名称')).toHaveValue('合成项目')
  })
})
