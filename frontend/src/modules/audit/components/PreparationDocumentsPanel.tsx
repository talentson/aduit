import { useState } from 'react'
import { Alert, Button, Modal, Space, Table, Tag, Typography, message } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { workbenchCaseAPI } from '../../../api'
import type { RenderedDocument, RenderResult } from '../../../api/workbenchCase'

interface PreparationDocumentsPanelProps {
  projectId: string
  mdHashes: Record<string, string | null>
  onHashesChange: (hashes: Record<string, string>) => void
}

export default function PreparationDocumentsPanel({
  projectId, mdHashes, onHashesChange,
}: PreparationDocumentsPanelProps) {
  const [rendering, setRendering] = useState(false)
  const [renderingOne, setRenderingOne] = useState<string | null>(null)
  const [result, setResult] = useState<RenderResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [preview, setPreview] = useState<{ name: string; text: string } | null>(null)
  const [previewLoading, setPreviewLoading] = useState<string | null>(null)

  const render = async (only?: string) => {
    if (only) setRenderingOne(only)
    else setRendering(true)
    setError(null)
    try {
      const response = await workbenchCaseAPI.renderPreparationDocuments(projectId, mdHashes, only)
      setResult((current) => {
        if (!only || !current) return response
        const documents = current.documents.map((item) => {
          const updated = response.documents.find((next) => next.document === item.document)
          return updated ?? item
        })
        for (const item of response.documents) {
          if (!documents.some((existing) => existing.document === item.document)) documents.push(item)
        }
        return {
          ...response,
          documents,
          status: documents.length === 5 && documents.every((item) => item.status !== 'failed')
            ? 'complete' : 'partial',
        }
      })
      if (response.md_hashes) onHashesChange(response.md_hashes)
      if (response.status === 'partial') {
        message.error(only ? '该文书未生成；请查看失败项' : '部分文书未生成；请查看失败项，不能视为全部完成')
      } else if (only) {
        message.success('该文书已生成/确认，并核对演练标识')
      } else {
        message.success('五份准备文书已生成，并核对了演练标识')
      }
    } catch (err) {
      const error = err as Error & { data?: { code?: string; data?: { code?: string } } }
      const code = error?.data?.code ?? error?.data?.data?.code
      if (code === 'stale_docx') {
        setError('Word 产物可能被手工修改，引擎已拒绝覆盖。请先核对 DOCX 与 Markdown，并把确认后的修改合回 Markdown；本页不提供强制覆盖。')
      } else {
        setError(err instanceof Error ? err.message : '文书生成失败')
      }
    } finally {
      setRendering(false)
      setRenderingOne(null)
    }
  }

  const download = async (document: RenderedDocument) => {
    try {
      const blob = await workbenchCaseAPI.downloadPreparationDocument(projectId, document.docx_path)
      const url = URL.createObjectURL(blob)
      const anchor = window.document.createElement('a')
      anchor.href = url
      anchor.download = document.docx_path.split('/').pop() ?? '演练文书.docx'
      anchor.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      message.error(err instanceof Error ? err.message : '下载失败')
    }
  }

  const saveBlob = (blob: Blob, path: string) => {
    const url = URL.createObjectURL(blob)
    const anchor = window.document.createElement('a')
    anchor.href = url
    anchor.download = path.split('/').pop() ?? '演练文书'
    anchor.click()
    URL.revokeObjectURL(url)
  }

  const downloadMarkdown = async (document: RenderedDocument) => {
    try {
      const blob = await workbenchCaseAPI.downloadPreparationMarkdown(projectId, document.md_path)
      saveBlob(blob, document.md_path)
    } catch (err) {
      message.error(err instanceof Error ? err.message : 'Markdown 下载失败')
    }
  }

  const inspect = async (document: RenderedDocument) => {
    setPreviewLoading(document.docx_path)
    try {
      const data = await workbenchCaseAPI.inspectPreparationDocument(projectId, document.docx_path)
      setPreview({ name: document.docx_path.split('/').pop() ?? 'DOCX 文本', text: data.text })
    } catch (err) {
      message.error(err instanceof Error ? err.message : '文本提取失败')
    } finally {
      setPreviewLoading(null)
    }
  }

  const columns: ColumnsType<RenderedDocument> = [
    { title: '文书', dataIndex: 'document' },
    { title: '项目内路径', dataIndex: 'docx_path' },
    {
      title: '演练标识', dataIndex: 'marker_verified', width: 110,
      render: (verified: boolean) => <Tag color={verified ? 'green' : 'red'}>{verified ? '已核对' : '未核对'}</Tag>,
    },
    {
      title: '状态', dataIndex: 'status', width: 110,
      render: (status: string) => (
        <Tag color={status === 'failed' ? 'red' : status === 'rendered' ? 'blue' : 'default'}>
          {status === 'rendered' ? '已生成' : status === 'unchanged' ? '无变化' : '失败'}
        </Tag>
      ),
    },
    { title: 'SHA-256', dataIndex: 'sha256', render: (hash?: string) => hash ? `${hash.slice(0, 16)}…` : '—' },
    {
      title: '操作', key: 'action', width: 360,
      render: (_, document) => (
        <Space size={4} wrap>
          <Button
            size="small"
            loading={renderingOne === document.document}
            disabled={rendering || renderingOne !== null}
            onClick={() => void render(document.document)}
          >生成本份</Button>
          <Button size="small" onClick={() => void downloadMarkdown(document)}>Markdown</Button>
          <Button size="small" disabled={document.status === 'failed'} onClick={() => void download(document)}>DOCX</Button>
          <Button
            size="small"
            loading={previewLoading === document.docx_path}
            disabled={document.status === 'failed'}
            onClick={() => void inspect(document)}
          >抽查文本</Button>
        </Space>
      ),
    },
  ]

  return (
    <section data-testid="preparation-documents-panel" style={{ marginTop: 24 }}>
      <Space direction="vertical" size={12} style={{ width: '100%' }}>
        <Space wrap>
          <Button type="primary" loading={rendering} disabled={renderingOne !== null} onClick={() => void render()}>
            生成/更新五份准备 DOCX
          </Button>
          <span>仅更新演练副本；不签署、不盖章、不产生真实送达。</span>
        </Space>
        {error ? <Alert type="error" showIcon message="文书未全部生成" description={error} /> : null}
        {result?.status === 'partial' ? (
          <Alert
            type="error"
            showIcon
            message="部分文书失败"
            description={result.documents.filter((item) => item.status === 'failed').map((item) => `${item.document}: ${item.code === 'stale_docx' ? 'DOCX 可能被手工修改，已拒绝覆盖；请先核对并合回 Markdown' : item.error}`).join('；')}
          />
        ) : null}
        {result ? <Table rowKey="document" columns={columns} dataSource={result.documents} pagination={false} size="small" /> : null}
      </Space>
      <Modal
        open={preview !== null}
        title={preview ? `DOCX 文本抽查：${preview.name}` : 'DOCX 文本抽查'}
        footer={<Button onClick={() => setPreview(null)}>关闭</Button>}
        width={760}
        onCancel={() => setPreview(null)}
      >
        <Alert type="info" showIcon message="仅提取当前已登记且哈希未变化的 DOCX 文本；空白签字/盖章/日期不代表已完成签署。" style={{ marginBottom: 12 }} />
        <Typography.Paragraph style={{ whiteSpace: 'pre-wrap', maxHeight: '55vh', overflow: 'auto' }}>
          {preview?.text ?? ''}
        </Typography.Paragraph>
      </Modal>
    </section>
  )
}
