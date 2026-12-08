import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { isCancel } from 'axios'
import { Alert, Button, Drawer, Empty, Input, Modal, Select, Space, Table, Tag, Typography } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { ReloadOutlined, SearchOutlined } from '@ant-design/icons'
import { workbenchCaseAPI } from '../../../api'
import { parseError } from '../../../utils/errorHandler'
import type {
  WorkpaperFile,
  WorkpaperFormat,
  WorkpaperGroup,
  WorkpaperOverview,
} from '../../../api/workbenchCase'
import MaskedExportPanel from './MaskedExportPanel'
import styles from './WorkbenchEvidenceStep.module.css'

const WorkpaperPdfPreview = lazy(() => import('./WorkpaperPdfPreview'))

const FORMAT_LABELS: Record<WorkpaperFormat, string> = { md: 'Markdown', docx: 'DOCX', pdf: 'PDF' }

function errorMessage(error: unknown): string {
  return parseError(error).message || '读取失败'
}

function formatSize(size: number): string {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KiB`
  return `${(size / 1024 / 1024).toFixed(1)} MiB`
}

function includesKeyword(group: WorkpaperGroup, keyword: string): boolean {
  if (!keyword) return true
  const haystack = [
    group.id, group.title, group.evidence_ids.join(' '),
    ...group.files.map((file) => file.name),
    ...group.issues.map((issue) => `${issue.id} ${issue.title}`),
  ].join(' ').toLocaleLowerCase('zh-CN')
  return haystack.includes(keyword.toLocaleLowerCase('zh-CN'))
}

interface PreviewState {
  file: WorkpaperFile
  text?: string
  notice?: string
  blobUrl?: string
  loading: boolean
  error?: string
}

function FilePreview({ projectId, initial }: { projectId: string; initial: WorkpaperFile }) {
  const [state, setState] = useState<PreviewState>({ file: initial, loading: true })
  const objectUrl = useRef<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    let cancelled = false
    setState({ file: initial, loading: true })
    if (initial.format === 'md' || initial.format === 'docx') {
      workbenchCaseAPI.getWorkpaperText(projectId, initial.path, controller.signal)
        .then((data) => {
          if (!cancelled) {
            setState({ file: initial, loading: false, text: data.text, notice: data.message })
          }
        })
        .catch((error: unknown) => {
          if (!cancelled && !isCancel(error)) {
            setState({ file: initial, loading: false, error: errorMessage(error) })
          }
        })
    } else {
      workbenchCaseAPI.getWorkpaperBinary(projectId, initial.path, controller.signal)
        .then((blob) => {
          if (cancelled) return
          const url = URL.createObjectURL(blob)
          objectUrl.current = url
          setState({ file: initial, loading: false, blobUrl: url })
        })
        .catch((error: unknown) => {
          if (!cancelled && !isCancel(error)) {
            setState({ file: initial, loading: false, error: errorMessage(error) })
          }
        })
    }
    return () => {
      cancelled = true
      controller.abort()
      if (objectUrl.current) URL.revokeObjectURL(objectUrl.current)
      objectUrl.current = null
    }
  }, [projectId, initial])

  if (state.loading) return <Typography.Text>正在读取受控案卷文件…</Typography.Text>
  if (state.error) return <Alert type="error" showIcon message="预览失败" description={state.error} />
  if (state.file.format === 'pdf' && state.blobUrl) {
    return (
      <Suspense fallback={<Typography.Text>正在加载 PDF 阅读器…</Typography.Text>}>
        <WorkpaperPdfPreview
          blobUrl={state.blobUrl}
          onError={(message) => setState((current) => ({ ...current, error: message }))}
        />
      </Suspense>
    )
  }
  return (
    <div>
      {state.notice ? <Alert type="info" showIcon message={state.notice} style={{ marginBottom: 12 }} /> : null}
      {state.file.format === 'md' ? (
        <article className={styles.markdownPreview}>
          <ReactMarkdown
            skipHtml
            components={{
              img: ({ alt }) => <span>[图片未加载：{alt || '无说明'}]</span>,
              a: ({ children }) => <span>{children}</span>,
            }}
          >
            {state.text ?? ''}
          </ReactMarkdown>
        </article>
      ) : (
        <Typography.Paragraph style={{ whiteSpace: 'pre-wrap', maxHeight: '60vh', overflow: 'auto' }}>
          {state.text}
        </Typography.Paragraph>
      )}
    </div>
  )
}

export default function WorkbenchWorkpaperReadOnlyStep({ projectId }: { projectId: string }) {
  const [overview, setOverview] = useState<WorkpaperOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)
  const [keyword, setKeyword] = useState('')
  const [formatFilter, setFormatFilter] = useState('')
  const [flowFilter, setFlowFilter] = useState('')
  const [linkFilter, setLinkFilter] = useState('')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [previewFile, setPreviewFile] = useState<WorkpaperFile | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    let cancelled = false
    setLoading(true)
    setError(null)
    workbenchCaseAPI.getWorkpapers(projectId, controller.signal)
      .then((data) => { if (!cancelled) setOverview(data) })
      .catch((reason: unknown) => {
        if (!cancelled && !isCancel(reason)) {
          setError(errorMessage(reason))
          setOverview(null)
        }
      })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => {
      cancelled = true
      controller.abort()
    }
  }, [projectId, reloadToken])

  const flowOptions = useMemo(() => {
    const values = new Set<string>()
    overview?.groups.forEach((group) => group.flow_statuses.forEach((status) => values.add(status)))
    return Array.from(values).map((value) => ({ value, label: value }))
  }, [overview])

  const filtered = useMemo(() => (
    (overview?.groups ?? []).filter((group) => {
      if (!includesKeyword(group, keyword.trim())) return false
      if (formatFilter && !group.files.some((file) => file.format === formatFilter)) return false
      if (flowFilter && !group.flow_statuses.includes(flowFilter)) return false
      if (linkFilter === 'unlinked' && !group.unlinked) return false
      if (linkFilter === 'missing' && !group.missing_registered) return false
      return true
    })
  ), [overview, keyword, formatFilter, flowFilter, linkFilter])

  const selected = overview?.groups.find((group) => group.id === selectedId) ?? null
  const hasFilters = Boolean(keyword || formatFilter || flowFilter || linkFilter)

  const download = async (file: WorkpaperFile) => {
    try {
      const blob = await workbenchCaseAPI.downloadWorkpaper(projectId, file.path)
      const url = URL.createObjectURL(blob)
      const anchor = window.document.createElement('a')
      anchor.href = url
      anchor.download = file.name
      anchor.click()
      setTimeout(() => URL.revokeObjectURL(url), 0)
    } catch (reason) {
      setError(errorMessage(reason))
    }
  }

  const columns: ColumnsType<WorkpaperGroup> = [
    {
      title: '底稿编号', dataIndex: 'workpaper_id', width: 120, fixed: 'left',
      render: (value: string, group) => value || group.id,
    },
    {
      title: '标题 / 文件', width: 300,
      render: (_, group) => (
        <div className={styles.linkStack}>
          <strong>{group.title || (group.missing_registered ? '台账登记文件缺失' : '未命名文件')}</strong>
          <span className={styles.secondary}>{group.files.map((file) => file.name).join('、') || '目录中无对应文件'}</span>
        </div>
      ),
    },
    {
      title: '关联问题', width: 210,
      render: (_, group) => group.issues.length ? group.issues.map((issue) => (
        <div key={issue.id}>{issue.id} {issue.title}</div>
      )) : '未关联问题',
    },
    { title: '证据编号', dataIndex: 'evidence_ids', width: 180, render: (ids: string[]) => ids.join('、') || '—' },
    {
      title: '流转 / 整改', width: 160,
      render: (_, group) => (
        <div className={styles.linkStack}>
          <span>{group.flow_statuses.join('、') || '未登记流转状态'}</span>
          <span className={styles.secondary}>{group.rectification_statuses.join('、') || '未登记整改状态'}</span>
        </div>
      ),
    },
    {
      title: '核对提示', width: 150,
      render: (_, group) => (
        <Space size={4} wrap>
          {group.missing_registered ? <Tag color="red">登记文件未找到</Tag> : null}
          {group.unlinked ? <Tag color="orange">未关联问题</Tag> : null}
          {!group.missing_registered && !group.unlinked ? <Tag color="green">已关联</Tag> : null}
        </Space>
      ),
    },
    {
      title: '操作', width: 110, fixed: 'right',
      render: (_, group) => (
        <Space size={0}>
          {group.files[0] ? (
            <Button type="link" size="small" aria-label={`预览 ${group.files[0].name}`} onClick={() => { const file = group.files[0]; if (file) setPreviewFile(file) }}>
              预览
            </Button>
          ) : null}
          <Button type="link" size="small" aria-label={`查看 ${group.id} 详情`} onClick={() => setSelectedId(group.id)}>
            详情
          </Button>
        </Space>
      ),
    },
  ]

  return (
    <section className={styles.panel} aria-label="案卷底稿只读清单" data-testid="workbench-case-workpaper-readonly">
      <div className={styles.header}>
        <div>
          <div className={styles.eyebrow}>CASE WORKPAPERS / 只读核对</div>
          <h2>案卷底稿</h2>
          <p>按 DG 编号核对 Markdown 源文件与 DOCX/PDF 导出件，以及问题、证据和复核登记。不提供新建、编辑、重编号或状态流转。</p>
        </div>
        <Button icon={<ReloadOutlined />} loading={loading} onClick={() => setReloadToken((value) => value + 1)}>重新读取</Button>
      </div>

      {error ? <Alert type="error" showIcon message="底稿读取失败" description={error} /> : null}
      {overview ? (
        <>
          <div className={styles.stats} aria-label="底稿统计">
            <div><strong>{overview.summary.total_files}</strong><span>支持预览的文件</span></div>
            <div><strong>{overview.summary.missing_registered}</strong><span>登记文件未找到</span></div>
            <div><strong>{overview.summary.unlinked_groups}</strong><span>未关联问题</span></div>
            <div><strong>{overview.summary.pdf_files + overview.summary.docx_files}</strong><span>DOCX / PDF 导出件</span></div>
          </div>
          {overview.empty_code ? (
            <Alert type="info" showIcon message="当前没有可列出的底稿文件" description="尚无支持预览的底稿文件；这不代表无需编制、复核或底稿缺失。" />
          ) : null}
          {overview.warnings.length ? (
            <Alert type="warning" showIcon message={`${overview.warnings.length} 条关联或读取提示`} description={(
              <ul className={styles.warningList}>{overview.warnings.map((warning) => <li key={warning.code}>{warning.message}</li>)}</ul>
            )} />
          ) : null}
          <div className={styles.filters}>
            <Input allowClear prefix={<SearchOutlined />} aria-label="搜索底稿" placeholder="搜索 DG、文件名、问题、标题或证据" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
            <Select allowClear aria-label="按文件格式筛选" placeholder="全部格式" value={formatFilter || undefined} options={Object.entries(FORMAT_LABELS).map(([value, label]) => ({ value, label }))} onChange={(value) => setFormatFilter(value || '')} style={{ minWidth: 150 }} />
            <Select allowClear aria-label="按流转状态筛选" placeholder="全部流转状态" value={flowFilter || undefined} options={flowOptions} onChange={(value) => setFlowFilter(value || '')} style={{ minWidth: 170 }} />
            <Select allowClear aria-label="按关联核对筛选" placeholder="全部关联状态" value={linkFilter || undefined} options={[{ value: 'unlinked', label: '仅看未关联' }, { value: 'missing', label: '仅看登记缺失' }]} onChange={(value) => setLinkFilter(value || '')} style={{ minWidth: 170 }} />
            <Button disabled={!hasFilters} onClick={() => { setKeyword(''); setFormatFilter(''); setFlowFilter(''); setLinkFilter('') }}>清空筛选</Button>
            <span className={styles.count}>显示 {filtered.length} / {overview.groups.length} 组</span>
          </div>
          <Table<WorkpaperGroup>
            rowKey="id"
            columns={columns}
            dataSource={filtered}
            loading={loading}
            size="small"
            scroll={{ x: 1230 }}
            pagination={{ pageSize: 20, showSizeChanger: false }}
            locale={{ emptyText: hasFilters ? <Empty description="没有符合当前筛选条件的底稿" /> : <Empty description="暂无底稿文件" /> }}
          />
        </>
      ) : null}

      <Drawer title={`底稿详情 ${selected?.workpaper_id || selected?.id || ''}`} open={Boolean(selected)} width={720} onClose={() => setSelectedId(null)} destroyOnHidden>
        {selected ? (
          <div className={styles.detail}>
            <section>
              <h3>关联问题与证据</h3>
              {selected.issues.length ? selected.issues.map((issue) => (
                <div className={styles.linkCard} key={issue.id}>
                  <div><strong>{issue.id}</strong><span>{issue.title || '未填写问题标题'}</span></div>
                  <span>{issue.flow_status || '未登记流转状态'} / {issue.rectification_status || '未登记整改状态'}</span>
                </div>
              )) : <p className={styles.secondary}>问题台账没有登记该 DG 编号；不据此判断无需编制或存在质量问题。</p>}
              <dl>
                <dt>证据编号</dt><dd>{selected.evidence_ids.join('、') || '—'}</dd>
                <dt>复核留痕登记</dt><dd>{selected.review_paths.length ? selected.review_paths.map((path) => <code className={styles.path} key={path}>{path}</code>) : '—'}</dd>
              </dl>
              <Alert type="info" showIcon message="以上仅为台账登记关系，不证明复核、签字或盖章已经完成。" />
            </section>
            <section>
              <h3>源文件与导出件</h3>
              <p className={styles.secondary}>同名不同格式并列展示；系统尚未校验 Markdown、DOCX 与 PDF 的内容是否一致。</p>
              {selected.files.length ? selected.files.map((file) => (
                <div className={styles.linkCard} key={file.path}>
                  <div>
                    <strong>{file.name}</strong>
                    <span>{FORMAT_LABELS[file.format]} · {formatSize(file.size)}</span>
                  </div>
                  <Space>
                    <Button size="small" aria-label={`预览 ${file.name}`} onClick={() => setPreviewFile(file)}>预览</Button>
                    <Button size="small" aria-label={`下载 ${file.name}`} onClick={() => void download(file)}>下载</Button>
                    <MaskedExportPanel projectId={projectId} sourcePath={file.path} sourceName={file.name} />
                  </Space>
                </div>
              )) : <Alert type="warning" showIcon message="问题台账登记了该底稿编号，但底稿目录第一层没有匹配文件。" />}
            </section>
          </div>
        ) : null}
      </Drawer>

      <Modal
        open={Boolean(previewFile)}
        title={previewFile ? `只读预览：${previewFile.name}` : '底稿预览'}
        width={900}
        footer={<Button onClick={() => setPreviewFile(null)}>关闭</Button>}
        onCancel={() => setPreviewFile(null)}
        destroyOnHidden
      >
        {previewFile ? <FilePreview key={previewFile.path} projectId={projectId} initial={previewFile} /> : null}
      </Modal>
    </section>
  )
}
