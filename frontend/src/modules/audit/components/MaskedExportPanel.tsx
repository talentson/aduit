import { useEffect, useMemo, useRef, useState } from 'react'
import { isCancel } from 'axios'
import { Alert, Button, Checkbox, Input, Modal, Space, Tag, Typography } from 'antd'
import { SafetyCertificateOutlined } from '@ant-design/icons'
import { workbenchCaseAPI } from '../../../api'
import type { MaskedExportBatch, MaskedExportPreview } from '../../../api/workbenchCase'
import { useAuthStore } from '../../../stores/auth'
import { parseError } from '../../../utils/errorHandler'

const MASKABLE_FORMATS = new Set(['md', 'txt', 'csv', 'docx'])
const STATUS_LABELS = {
  pending: { text: '待他人复核', color: 'orange' },
  approved: { text: '已他人复核', color: 'green' },
  rejected: { text: '已退回', color: 'red' },
} as const

function messageOf(error: unknown): string {
  return parseError(error).message || '操作失败，请稍后重试'
}

function newIdempotencyKey(): string {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID()
  return `mask-${Date.now()}-${Math.random().toString(36).slice(2)}`
}

export default function MaskedExportPanel({
  projectId,
  sourcePath,
  sourceName,
}: {
  projectId: string
  sourcePath: string
  sourceName: string
}) {
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState<MaskedExportBatch[]>([])
  const [bindingCreatorId, setBindingCreatorId] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [busyId, setBusyId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [termsText, setTermsText] = useState('')
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({})
  const [confirmations, setConfirmations] = useState<Record<string, boolean>>({})
  const [preview, setPreview] = useState<MaskedExportPreview | null>(null)
  const [previewLoading, setPreviewLoading] = useState(false)
  const idempotencyKey = useRef(newIdempotencyKey())
  const requestSequence = useRef(0)
  const userId = useAuthStore((state) => state.user?.id ?? '')
  const role = useAuthStore((state) => state.user?.role ?? '')
  const hasReviewRole = ['reviewer', 'admin', 'superadmin'].includes(role)
  const hasCaseAccess = role === 'admin' || role === 'superadmin'
    || (Boolean(userId) && bindingCreatorId === userId)
  const canReview = hasReviewRole && hasCaseAccess

  const supportsMasking = useMemo(() => {
    const extension = sourceName.split('.').pop()?.toLowerCase() ?? ''
    return MASKABLE_FORMATS.has(extension)
  }, [sourceName])

  const loadBatches = async (signal?: AbortSignal) => {
    const sequence = ++requestSequence.current
    setLoading(true)
    setError(null)
    try {
      const data = await workbenchCaseAPI.getMaskedExports(projectId, signal)
      if (sequence === requestSequence.current) {
        setItems(data.items.filter((item) => item.source_path === sourcePath))
      }
    } catch (reason) {
      if (!isCancel(reason) && sequence === requestSequence.current) setError(messageOf(reason))
    } finally {
      if (sequence === requestSequence.current) setLoading(false)
    }
  }

  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    setBindingCreatorId(null)
    void workbenchCaseAPI.getBinding(projectId)
      .then((binding) => {
        if (!controller.signal.aborted) setBindingCreatorId(binding.created_by)
      })
      .catch(() => {
        // 无法确认创建者时不显示复核操作；批次 API 的 ACL 仍是最终硬边界。
        if (!controller.signal.aborted) setBindingCreatorId(null)
      })
    void loadBatches(controller.signal)
    return () => {
      controller.abort()
      requestSequence.current += 1
    }
    // 仅在打开、项目或源文件变化时重新载入；手动刷新调用同一函数。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, projectId, sourcePath])

  if (!supportsMasking) return null

  const generate = async () => {
    const extraTerms = Array.from(new Set(
      termsText.split(/\r?\n/).map((term) => term.trim()).filter(Boolean),
    ))
    setBusyId('generate')
    setError(null)
    try {
      await workbenchCaseAPI.createMaskedExport(
        projectId,
        { source_path: sourcePath, extra_terms: extraTerms },
        idempotencyKey.current,
      )
      idempotencyKey.current = newIdempotencyKey()
      setTermsText('')
      await loadBatches()
    } catch (reason) {
      setError(messageOf(reason))
    } finally {
      setBusyId(null)
    }
  }

  const review = async (batch: MaskedExportBatch, decision: 'approved' | 'rejected') => {
    const note = (reviewNotes[batch.id] ?? '').trim()
    const confirmed = Boolean(confirmations[batch.id])
    if (!note || (decision === 'approved' && !confirmed)) return
    setBusyId(batch.id)
    setError(null)
    try {
      const updated = await workbenchCaseAPI.reviewMaskedExport(projectId, batch.id, {
        decision, note, confirmation_checked: confirmed,
      })
      setItems((current) => current.map((item) => item.id === batch.id ? updated : item))
      setReviewNotes((current) => ({ ...current, [batch.id]: '' }))
      setConfirmations((current) => ({ ...current, [batch.id]: false }))
    } catch (reason) {
      setError(messageOf(reason))
    } finally {
      setBusyId(null)
    }
  }

  const openPreview = async (batch: MaskedExportBatch) => {
    setPreviewLoading(true)
    setError(null)
    try {
      const data = await workbenchCaseAPI.getMaskedExportPreview(projectId, batch.id)
      setPreview(data)
    } catch (reason) {
      setError(messageOf(reason))
    } finally {
      setPreviewLoading(false)
    }
  }

  const download = async (batch: MaskedExportBatch) => {
    setBusyId(batch.id)
    setError(null)
    try {
      const blob = await workbenchCaseAPI.downloadMaskedExport(projectId, batch.id)
      const url = URL.createObjectURL(blob)
      const anchor = window.document.createElement('a')
      anchor.href = url
      anchor.download = `masked-${batch.id}.${batch.format}`
      anchor.click()
      setTimeout(() => URL.revokeObjectURL(url), 0)
      setItems((current) => current.map((item) => item.id === batch.id
        ? { ...item, downloaded_at: new Date().toISOString() }
        : item))
    } catch (reason) {
      setError(messageOf(reason))
    } finally {
      setBusyId(null)
    }
  }

  return (
    <>
      <Button size="small" aria-label={`脱敏外发 ${sourceName}`} onClick={() => setOpen(true)}>
        脱敏外发
      </Button>
      <Modal
        open={open}
        title={`脱敏外发与人工复核：${sourceName}`}
        width={820}
        footer={<Button onClick={() => { setOpen(false); setPreview(null); setError(null) }}>关闭</Button>}
        onCancel={() => { setOpen(false); setPreview(null); setError(null) }}
        destroyOnHidden
      >
        <div style={{ display: 'grid', gap: 16 }}>
          <Alert
            type="warning"
            showIcon
            message="自动识别可能遗漏，生成件必须由他人复核后才能下载"
            description="支持手机、身份证、邮箱和通过校验的银行卡；中文姓名、单位、项目名等可在下方补充精确词。附加词仅用于本次生成，不写入批次记录或操作日志。复核通过不代表系统证明无敏感信息，也不证明副本已彻底脱敏。"
          />
          <section>
            <Typography.Title level={5}>1. 生成独立副本</Typography.Title>
            <Input.TextArea
              aria-label="补充精确词"
              rows={3}
              maxLength={2000}
              value={termsText}
              onChange={(event) => setTermsText(event.target.value)}
              placeholder="每行一个需要额外替换的完整词语，例如具体姓名或单位名称；留空则只使用自动规则"
            />
            <Space style={{ marginTop: 8 }} wrap>
              <Button
                type="primary"
                aria-label="生成独立脱敏副本"
                icon={<SafetyCertificateOutlined />}
                loading={busyId === 'generate'}
                onClick={() => void generate()}
              >
                生成独立脱敏副本
              </Button>
              <span className="secondary">原件不修改；每次生成使用新批次，不覆盖旧副本。</span>
            </Space>
          </section>

          {error ? <Alert type="error" showIcon message="操作未完成" description={error} /> : null}

          {preview ? (
            <section aria-label="脱敏副本预览">
              <Space style={{ marginBottom: 8 }}>
                <Button size="small" onClick={() => setPreview(null)}>返回复核列表</Button>
                <strong>脱敏文本预览</strong>
              </Space>
              <Alert type="info" message={preview.message} style={{ marginBottom: 8 }} />
              <Typography.Paragraph style={{ whiteSpace: 'pre-wrap', maxHeight: '32vh', overflow: 'auto' }}>
                {preview.text}
              </Typography.Paragraph>
            </section>
          ) : null}
          {previewLoading ? <Typography.Text>正在读取脱敏副本…</Typography.Text> : null}

          <section>
            <Space style={{ width: '100%', justifyContent: 'space-between' }}>
              <Typography.Title level={5} style={{ margin: 0 }}>2. 批次与人工复核</Typography.Title>
              <Button size="small" aria-label="刷新脱敏批次" loading={loading} onClick={() => void loadBatches()}>刷新</Button>
            </Space>
            {!items.length && !loading ? <Typography.Text type="secondary">该文件还没有脱敏批次。</Typography.Text> : null}
            <div style={{ display: 'grid', gap: 12, marginTop: 10 }}>
              {items.map((batch) => {
                const ownBatch = batch.created_by === userId
                const note = reviewNotes[batch.id] ?? ''
                const confirmed = Boolean(confirmations[batch.id])
                const status = STATUS_LABELS[batch.status]
                return (
                  <article
                    key={batch.id}
                    data-testid={`masked-export-${batch.id}`}
                    style={{ border: '1px solid #d9d9d9', borderRadius: 8, padding: 12 }}
                  >
                    <Space wrap>
                      <Tag color={status.color}>{status.text}</Tag>
                      <code>{batch.id}</code>
                      <span>替换 {batch.replacement_total} 处 · {batch.rule_version}</span>
                      {batch.downloaded_at ? <Typography.Text type="secondary">已下载</Typography.Text> : null}
                    </Space>
                    <ul style={{ margin: '8px 0', paddingLeft: 20 }}>
                      {batch.warnings.map((warning) => (
                        <li key={warning.code}><Typography.Text type="secondary">{warning.message}</Typography.Text></li>
                      ))}
                    </ul>
                    <Space wrap>
                      <Button size="small" aria-label={`预览脱敏副本 ${batch.id}`} onClick={() => void openPreview(batch)}>
                        预览脱敏副本
                      </Button>
                      {batch.status === 'approved' ? (
                        <Button
                          size="small"
                          type="primary"
                          aria-label={`下载脱敏副本 ${batch.id}`}
                          loading={busyId === batch.id}
                          onClick={() => void download(batch)}
                        >
                          下载脱敏副本
                        </Button>
                      ) : null}
                    </Space>

                    {batch.status === 'pending' && ownBatch ? (
                      <Alert style={{ marginTop: 10 }} type="info" showIcon message="生成人不能复核本人批次，请由另一管理员或有权访问本案卷的绑定创建者处理。" />
                    ) : null}
                    {batch.status === 'pending' && !ownBatch && !canReview ? (
                      <Alert
                        style={{ marginTop: 10 }}
                        type="warning"
                        showIcon
                        message={hasCaseAccess ? '当前账号没有复核角色，不能通过或退回。' : '仅绑定创建者或管理员可访问案卷；当前账号不能通过或退回。'}
                      />
                    ) : null}
                    {batch.status === 'pending' && !ownBatch && canReview ? (
                      <div style={{ marginTop: 10, display: 'grid', gap: 8 }}>
                        <Input.TextArea
                          aria-label={`复核意见 ${batch.id}`}
                          rows={2}
                          value={note}
                          onChange={(event) => setReviewNotes((current) => ({ ...current, [batch.id]: event.target.value }))}
                          placeholder="通过时说明已检查的范围；退回时写明仍需处理的问题"
                        />
                        <Checkbox
                          checked={confirmed}
                          onChange={(event) => setConfirmations((current) => ({ ...current, [batch.id]: event.target.checked }))}
                        >
                          已检查脱敏副本，理解自动识别和人工复核均不能保证无遗漏，并对本次外发内容负责
                        </Checkbox>
                        <Space>
                          <Button
                            size="small"
                            type="primary"
                            disabled={!note.trim() || !confirmed || busyId === batch.id}
                            onClick={() => void review(batch, 'approved')}
                          >
                            通过 {batch.id}
                          </Button>
                          <Button
                            size="small"
                            danger
                            disabled={!note.trim() || busyId === batch.id}
                            onClick={() => void review(batch, 'rejected')}
                          >
                            退回 {batch.id}
                          </Button>
                        </Space>
                      </div>
                    ) : null}
                    {batch.status !== 'pending' && batch.reviewed_by ? (
                      <Typography.Paragraph type="secondary" style={{ marginTop: 8, marginBottom: 0 }}>
                        复核人：{batch.reviewed_by}{batch.review_note ? `；意见：${batch.review_note}` : ''}
                      </Typography.Paragraph>
                    ) : null}
                  </article>
                )
              })}
            </div>
          </section>
        </div>
      </Modal>
    </>
  )
}
