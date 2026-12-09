import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Alert, Button, Collapse, Form, Input, InputNumber, Select, Space, Tag, message } from 'antd'
import { workbenchCaseAPI } from '../../../api'
import type {
  PreparationData,
  PreparationErrorData,
  PreparationField,
  PreparationIssue,
  PreparationPreflightIssue,
  PreparationPreflightResult,
  GateResult,
} from '../../../api'
import PreparationDocumentsPanel from './PreparationDocumentsPanel'
import PreparationGatePanel from './PreparationGatePanel'

interface WorkbenchPreparationStepProps {
  projectId: string
  onDirtyChange: (dirty: boolean) => void
  onGateChange?: (result: GateResult | null) => void
}

interface SaveError extends Error {
  status?: number
  data?: {
    message?: string
    data?: PreparationErrorData
  } & PreparationErrorData
}

const SOURCE_LABELS: Record<string, string> = {
  ledger: '项目台账',
  card: '项目卡',
  front_matter: '文书元数据',
  body: '正文/表格',
  derived: '派生',
}

function errorDetails(error: unknown): {
  text: string
  issues: PreparationIssue[]
  conflict?: PreparationErrorData
} {
  const err = error as SaveError
  const payload = err?.data?.data ?? err?.data
  const issues = Array.isArray(payload?.errors) ? payload.errors : []
  return {
    text: err?.message || '保存失败，案卷未被确认更新',
    issues,
    conflict: payload?.code === 'file_changed' || payload?.code === 'version_conflict'
      ? payload
      : undefined,
  }
}

function newIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID()
  return `preparation-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

function stringifyFormValues(values: Record<string, unknown>): Record<string, string> {
  return Object.fromEntries(
    Object.entries(values).map(([key, value]) => [
      key,
      value === null || value === undefined ? '' : String(value),
    ]),
  )
}

function normalizedSignature(values: Record<string, string | null>): string {
  return JSON.stringify(
    Object.fromEntries(Object.entries(values).sort(([left], [right]) => left.localeCompare(right))),
  )
}

function PreflightIssueList({
  title, issues, type, fieldLabels, onLocate,
}: {
  title: string
  issues: PreparationPreflightIssue[]
  type: 'error' | 'warning' | 'info'
  fieldLabels: Record<string, string>
  onLocate: (field: string) => void
}) {
  if (!issues.length) return null
  return (
    <Alert
      type={type}
      showIcon
      message={`${title}（${issues.length}）`}
      description={(
        <Space direction="vertical" size={8} style={{ width: '100%' }}>
          {issues.map((issue, index) => (
            <div key={`${issue.code}-${issue.field}-${issue.file}-${index}`}>
              <Space size={6} wrap>
                <strong>{issue.code}</strong>
                {issue.field ? <span>{fieldLabels[issue.field] ?? issue.field}</span> : null}
                {issue.file ? <span> · {issue.file}</span> : null}
                {issue.field && fieldLabels[issue.field]
                  && ['validation', 'mapping', 'manual_confirmation'].includes(issue.category) ? (
                    <Button
                      type="link"
                      size="small"
                      style={{ padding: 0 }}
                      aria-label={`定位到${fieldLabels[issue.field]}`}
                      onClick={() => onLocate(issue.field)}
                    >
                      定位字段
                    </Button>
                  ) : null}
              </Space>
              <div>{issue.action || issue.message}</div>
              {issue.details && Object.keys(issue.details).length ? (
                <div style={{ color: '#667085' }}>
                  {Object.entries(issue.details).map(([key, value]) => (
                    <span key={key} style={{ marginRight: 12 }}>
                      {key}: {typeof value === 'object' ? JSON.stringify(value) : String(value)}
                    </span>
                  ))}
                </div>
              ) : null}
            </div>
          ))}
        </Space>
      )}
    />
  )
}

function FieldEditor({ field }: { field: PreparationField }) {
  const label = (
    <Space size={6} wrap>
      <span>{field.label}</span>
      {field.readonly ? <Tag>只读</Tag> : null}
    </Space>
  )
  const rules = field.required && !field.readonly
    ? [{ required: true, whitespace: true, message: `请填写${field.label}` }]
    : []

  let editor = <Input allowClear disabled={field.readonly} />
  if (field.value_type === 'date') {
    editor = <Input type="date" disabled={field.readonly} />
  } else if (field.value_type === 'month') {
    editor = <Input type="month" disabled={field.readonly} />
  } else if (field.value_type === 'integer') {
    editor = <InputNumber min={0} precision={0} style={{ width: '100%' }} disabled={field.readonly} />
  } else if (field.value_type === 'percent') {
    editor = <Input addonAfter="%" disabled={field.readonly} />
  } else if (field.value_type === 'enum') {
    editor = <Select options={(field.options ?? []).map((value) => ({ value, label: value }))} allowClear disabled={field.readonly} />
  }

  return (
    <Form.Item
      name={field.key}
      label={label}
      rules={rules}
      extra={field.description}
      data-field-key={field.key}
    >
      {editor}
    </Form.Item>
  )
}

export default function WorkbenchPreparationStep({ projectId, onDirtyChange, onGateChange }: WorkbenchPreparationStepProps) {
  const [form] = Form.useForm<Record<string, string>>()
  const dirtyCallbackRef = useRef(onDirtyChange)
  dirtyCallbackRef.current = onDirtyChange
  const [data, setData] = useState<PreparationData | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [preflighting, setPreflighting] = useState(false)
  const [preflight, setPreflight] = useState<PreparationPreflightResult | null>(null)
  const [preflightSignature, setPreflightSignature] = useState<string | null>(null)
  const [preflightError, setPreflightError] = useState<string | null>(null)
  const [expandedGroups, setExpandedGroups] = useState<string[]>([])
  const [, setFormRevision] = useState(0)
  const fieldGroupRef = useRef<Record<string, string>>({})
  const fieldContainerRef = useRef<Record<string, HTMLDivElement | null>>({})
  const [saveError, setSaveError] = useState<string | null>(null)
  const [issues, setIssues] = useState<PreparationIssue[]>([])
  const [conflict, setConflict] = useState<PreparationErrorData | null>(null)
  const [reloadRequired, setReloadRequired] = useState(false)
  const [draftApplied, setDraftApplied] = useState(false)
  const [savedNotice, setSavedNotice] = useState<string | null>(null)
  const [unpersistedFields, setUnpersistedFields] = useState<string[]>([])
  const saveKeyRef = useRef(newIdempotencyKey())

  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const current = await workbenchCaseAPI.getPreparation(projectId)
      setData(current)
      form.setFieldsValue(current.values)
      setUnpersistedFields([])
      setIssues([])
      setConflict(null)
      setReloadRequired(false)
      setDraftApplied(false)
      setSaveError(null)
      setPreflight(null)
      setPreflightSignature(null)
      setPreflightError(null)
      setExpandedGroups(current.groups.map((group) => group.key))
      fieldGroupRef.current = Object.fromEntries(
        current.groups.flatMap((group) => group.fields.map((field) => [field.key, group.key])),
      )
      dirtyCallbackRef.current(false)
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : '准备信息读取失败')
    } finally {
      setLoading(false)
    }
  }, [form, projectId])

  useEffect(() => {
    void load()
  }, [load])

  const issueByField = useMemo(() => {
    const result: Record<string, PreparationIssue[]> = {}
    for (const issue of issues) {
      if (issue.field) (result[issue.field] ??= []).push(issue)
    }
    return result
  }, [issues])
  const fieldErrors = issues.map((issue) => issue.field).filter((key): key is string => Boolean(key))
  const fieldLabels = useMemo(() => Object.fromEntries(
    (data?.groups ?? []).flatMap((group) => group.fields.map((field) => [field.key, field.label])),
  ), [data])
  const preflightCurrentSignature = normalizedSignature({
    ...stringifyFormValues(form.getFieldsValue(true)),
    ...data?.file_hashes,
  })
  const preflightStale = Boolean(
    preflight && preflightSignature !== null && preflightSignature !== preflightCurrentSignature,
  )

  const locateField = (field: string) => {
    const groupKey = fieldGroupRef.current[field]
    if (!groupKey) return
    setExpandedGroups((current) => current.includes(groupKey) ? current : [...current, groupKey])
    window.setTimeout(() => {
      const container = fieldContainerRef.current[field]
      container?.scrollIntoView({ behavior: 'smooth', block: 'center' })
      const input = container?.querySelector<HTMLElement>('input, textarea, [role="combobox"]')
      input?.focus()
    }, 0)
  }

  const applySuggested = () => {
    if (!data?.suggested_values) return
    form.setFieldsValue(data.suggested_values)
    setFormRevision((current) => current + 1)
    setDraftApplied(true)
    setSavedNotice(null)
    onDirtyChange(true)
  }

  const runPreflight = async () => {
    if (!data || reloadRequired) return
    setPreflighting(true)
    setPreflightError(null)
    try {
      const rawValues = form.getFieldsValue(true)
      const values = Object.fromEntries(
        Object.entries(rawValues).map(([key, value]) => [
          key,
          value === null || value === undefined ? '' : String(value),
        ]),
      )
      const result = await workbenchCaseAPI.preflightPreparation(projectId, {
        values,
        base_hashes: data.file_hashes,
      })
      setPreflight(result)
      setPreflightSignature(normalizedSignature({ ...values, ...data.file_hashes }))
    } catch (error) {
      setPreflight(null)
      setPreflightError(error instanceof Error ? error.message : '预检未能完成，不能据此认定可以保存')
    } finally {
      setPreflighting(false)
    }
  }

  const save = async () => {
    if (!data || reloadRequired) return
    setSaving(true)
    setSaveError(null)
    setSavedNotice(null)
    setUnpersistedFields([])
    setIssues([])
    try {
      const rawValues = await form.validateFields()
      const values = Object.fromEntries(
        Object.entries(rawValues).map(([key, value]) => [
          key,
          value === null || value === undefined ? '' : String(value),
        ]),
      )
      const result = await workbenchCaseAPI.savePreparation(projectId, {
        values,
        expected_version: data.version,
        base_hashes: data.file_hashes,
      }, { idempotencyKey: saveKeyRef.current })
      // 兼容修复前已持久化的精简幂等响应：缺少读取元数据时保留当前结构，
      // 不能让一次网络重试把分组、来源和必填字段覆盖成 undefined。
      setData((current) => current ? { ...current, ...result } : result)
      form.setFieldsValue(result.values)
      setUnpersistedFields(result.unpersisted_fields ?? [])
      setPreflight(null)
      setPreflightSignature(null)
      setPreflightError(null)
      setFormRevision((current) => current + 1)
      onGateChange?.(null)
      setConflict(null)
      setDraftApplied(false)
      onDirtyChange(false)
      saveKeyRef.current = newIdempotencyKey()
      const recovery = result.recovery
      if (recovery && recovery.status && recovery.status !== 'complete') {
        setSaveError(`保存未全部完成：${recovery.status}。请按恢复提示处理，不能视为闭环。`)
      } else {
        const manualNotices = (result.warnings ?? []).filter(
          (warning) => warning.code === 'MANUAL_CONFIRMATION_REQUIRED',
        )
        if (result.unpersisted_fields?.length) {
          setSavedNotice(
            `已保存可写入字段，变更 ${result.changed_files?.length ?? 0} 个文件；`
            + `本次有 ${result.unpersisted_fields.length} 项未在案卷中恢复，已按案卷现值回显，请核对模板或人工补充。`,
          )
          message.warning('部分字段未保存')
        } else if (manualNotices.length) {
          setSavedNotice(
            `已保存已映射字段，变更 ${result.changed_files?.length ?? 0} 个文件；`
            + `另有 ${manualNotices.length} 项需人工补充，未视为已保存。`,
          )
          message.warning('部分字段需人工补充')
        } else {
          setSavedNotice(`准备信息已保存；变更 ${result.changed_files?.length ?? 0} 个文件。尚未生成或核验 DOCX。`)
          message.success('准备信息已保存')
        }
      }
    } catch (error) {
      if (error && typeof error === 'object' && 'errorFields' in error) {
        return
      }
      const details = errorDetails(error)
      setSaveError(details.text)
      setIssues(details.issues)
      if (details.conflict) {
        setConflict(details.conflict)
        setReloadRequired(true)
      }
      const fieldErrors = details.issues
        .filter((issue) => issue.field)
        .map((issue) => ({ name: issue.field as string, errors: [issue.message] }))
      if (fieldErrors.length) form.setFields(fieldErrors)
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <div data-testid="preparation-loading">正在从项目卡、台账和文书恢复准备信息…</div>
  if (loadError || !data) {
    return (
      <Alert
        type="error"
        showIcon
        message="准备信息读取失败"
        description={loadError}
        action={<Button onClick={() => void load()}>重试</Button>}
      />
    )
  }

  const hasSuggestion = Boolean(data.suggested_values && Object.keys(data.suggested_values).length)

  return (
    <div data-testid="workbench-step-preparation">
      <Space direction="vertical" size={12} style={{ width: '100%' }}>
        <Alert
          type="info"
          showIcon
          message="此处只维护隔离演练副本"
          description="保存会同步项目卡、已映射文书和项目/事项台账。门禁通过不代表真实送达、签署或法定程序已完成。"
        />
        <Space wrap>
          <Button
            onClick={applySuggested}
            disabled={!hasSuggestion || reloadRequired}
            title={hasSuggestion ? '只填入表单，不会自动保存' : '服务器未配置已批准演练初稿'}
          >
            填入已批准演练初稿
          </Button>
          <Button loading={preflighting} disabled={saving || reloadRequired} onClick={() => void runPreflight()}>
            只读兼容预检
          </Button>
          <Button type="primary" loading={saving} disabled={preflighting || reloadRequired} onClick={() => void save()}>
            保存准备信息
          </Button>
          <Button onClick={() => void load()} disabled={saving || preflighting}>重新读取案卷</Button>
          <Tag>版本 {data.version}</Tag>
        </Space>
        {draftApplied ? <Alert type="warning" showIcon message="初稿已填入表单，尚未保存；请逐项核对后点击“保存准备信息”。" /> : null}
        {savedNotice ? <Alert type={unpersistedFields.length ? 'warning' : 'success'} showIcon message={savedNotice} /> : null}
        {unpersistedFields.length ? (
          <Alert
            type="warning"
            showIcon
            message={`本次有 ${unpersistedFields.length} 项未保存到案卷`}
            description={(
              <Space size={[6, 6]} wrap>
                {unpersistedFields.map((key) => (
                  <Button key={key} size="small" onClick={() => locateField(key)}>
                    {fieldLabels[key] ?? key}
                  </Button>
                ))}
              </Space>
            )}
          />
        ) : null}
        {preflightError ? <Alert type="error" showIcon message="预检未完成，不能认定可以保存" description={preflightError} /> : null}
        {preflight ? (
          <div data-testid="preparation-preflight-result">
            <Space direction="vertical" size={8} style={{ width: '100%' }}>
              {preflightStale ? (
                <Alert
                  data-testid="preparation-preflight-stale"
                  type="warning"
                  showIcon
                  message="报告已过期：表单值或文书哈希在预检后发生变化"
                  description="以下为上次预检结果，仅作参考；修改后请重新预检，不要据此认定当前状态仍可保存。"
                />
              ) : null}
              <Alert
                type={preflightStale ? 'warning' : preflight.can_save ? (preflight.manual.length ? 'warning' : 'success') : 'error'}
                showIcon
                message={preflight.can_save ? '只读预检通过，尚未保存' : '只读预检发现阻断项，暂不建议保存'}
                description={(
                  <span>
                    {preflight.next_action} 预检只模拟当前表单和文件状态，不替代保存时的版本/哈希复核，也不等于准备门禁通过。
                  </span>
                )}
              />
              <PreflightIssueList title="阻断项" issues={preflight.blockers} type="error" fieldLabels={fieldLabels} onLocate={locateField} />
              <PreflightIssueList title="需人工补充" issues={preflight.manual} type="warning" fieldLabels={fieldLabels} onLocate={locateField} />
              <PreflightIssueList title="提示" issues={preflight.notices} type="info" fieldLabels={fieldLabels} onLocate={locateField} />
            </Space>
          </div>
        ) : null}
        {saveError ? (
          <Alert
            type="error"
            showIcon
            message={saveError}
            description={conflict ? '你的输入仍保留在表单中。为避免覆盖外部修改，请核对后载入当前案卷值，再重新修改和保存。' : undefined}
            action={conflict ? <Button onClick={() => void load()}>载入当前案卷值</Button> : undefined}
          />
        ) : null}
        {issues.filter((issue) => !issue.field).map((issue, index) => (
          <Alert key={`${issue.code}-${index}`} type="error" showIcon message={`${issue.code}：${issue.message}`} description={issue.file} />
        ))}
        {(data.warnings ?? []).map((warning, index) => (
          <Alert key={`${warning.code}-${index}`} type="warning" showIcon message={warning.message} />
        ))}
        <Form
          form={form}
          layout="vertical"
          onValuesChange={() => {
            setSavedNotice(null)
            setPreflightError(null)
            setFormRevision((current) => current + 1)
            saveKeyRef.current = newIdempotencyKey()
            onDirtyChange(true)
          }}
        >
          <Collapse
            activeKey={expandedGroups}
            onChange={(keys) => setExpandedGroups(Array.isArray(keys) ? keys.map(String) : [String(keys)])}
            items={data.groups.map((group) => ({
              key: group.key,
              label: group.label,
              children: (
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '0 20px' }}>
                  {group.fields.map((field) => {
                    const sources = data.sources[field.key] ?? []
                    return (
                      <div
                        key={field.key}
                        ref={(element) => { fieldContainerRef.current[field.key] = element }}
                      >
                        <FieldEditor field={field} />
                        <div style={{ margin: '-8px 0 14px', color: '#667085', fontSize: 12 }}>
                          来源：{sources.length
                            ? sources.map((source) => `${SOURCE_LABELS[source.kind] ?? source.kind}${source.location ? ` · ${source.location}` : ''}`).join('；')
                            : '尚未定位'}
                          {unpersistedFields.includes(field.key) ? (
                            <div role="alert" style={{ color: '#b54708' }}>
                              本次填写未在案卷中恢复，当前显示案卷值；请核对映射或人工补充。
                            </div>
                          ) : null}
                          {(issueByField[field.key]?.length ?? 0) > 0 && !fieldErrors.includes(field.key)
                            ? issueByField[field.key]?.map((issue) => (
                              <div key={issue.code} role="alert" style={{ color: '#b42318' }}>{issue.message}</div>
                            ))
                            : null}
                        </div>
                      </div>
                    )
                  })}
                </div>
              ),
            }))}
          />
        </Form>
        {data ? (
          <PreparationDocumentsPanel
            projectId={projectId}
            mdHashes={data.file_hashes}
            onHashesChange={(mdHashes) => setData((current) => current ? {
              ...current,
              file_hashes: { ...current.file_hashes, ...mdHashes },
            } : current)}
          />
        ) : null}
        <PreparationGatePanel
          projectId={projectId}
          onGateChange={(result) => onGateChange?.(result)}
        />
      </Space>
    </div>
  )
}
