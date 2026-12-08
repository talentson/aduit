import { useEffect, useMemo, useState } from 'react'
import { isCancel } from 'axios'
import { Alert, Button, Drawer, Empty, Input, Select, Space, Table, Tag, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { ReloadOutlined, SearchOutlined } from '@ant-design/icons'
import { workbenchCaseAPI } from '../../../api'
import { parseError } from '../../../utils/errorHandler'
import type {
  EvidenceFileState,
  EvidenceOverview,
  EvidenceRecord,
} from '../../../api/workbenchCase'
import MaskedExportPanel from './MaskedExportPanel'
import styles from './WorkbenchEvidenceStep.module.css'

const FILE_LABELS: Record<EvidenceFileState['status'], { text: string; color: string }> = {
  present: { text: '文件存在', color: 'green' },
  missing: { text: '登记文件未找到', color: 'red' },
  unregistered: { text: '未登记文件', color: 'default' },
  ambiguous: { text: '匹配多个文件', color: 'orange' },
  unsafe: { text: '路径不安全', color: 'red' },
  not_file: { text: '路径不是文件', color: 'orange' },
  unreadable: { text: '目录无法读取', color: 'red' },
}

const EMPTY_MESSAGES = {
  preparation_empty: '当前处于准备阶段，证据台账为空不等于证据缺失。',
  implementation_empty: '项目已进入实施阶段，但证据台账尚无记录；本页不代替门禁判断是否必须取证。',
  ledger_empty: '证据台账暂无记录；请结合项目阶段和问题台账人工核对。',
} as const

function errorMessage(error: unknown): string {
  if (error instanceof Error) return parseError(error).message
  return parseError(error).message || '未知读取错误'
}

function includesKeyword(record: EvidenceRecord, keyword: string): boolean {
  if (!keyword) return true
  const haystack = [
    record.id, record.name, record.purpose, record.category,
    record.attachment_type, record.workpaper_id, record.issue_ids.join(' '),
    record.items.map((item) => `${item.id} ${item.name}`).join(' '),
  ].join(' ').toLocaleLowerCase('zh-CN')
  return haystack.includes(keyword.toLocaleLowerCase('zh-CN'))
}

function FileStatus({ file }: { file: EvidenceFileState }) {
  const label = FILE_LABELS[file.status]
  const detail = file.path || file.message || file.candidates?.join('\n')
  return (
    <Tooltip title={detail || label.text}>
      <Tag color={label.color}>{label.text}</Tag>
    </Tooltip>
  )
}

export default function WorkbenchEvidenceStep({ projectId }: { projectId: string }) {
  const [overview, setOverview] = useState<EvidenceOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)
  const [keyword, setKeyword] = useState('')
  const [itemFilter, setItemFilter] = useState('')
  const [fileFilter, setFileFilter] = useState('')
  const [selectedKey, setSelectedKey] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    let cancelled = false
    setLoading(true)
    setError(null)
    workbenchCaseAPI.getEvidence(projectId, controller.signal)
      .then((data) => {
        if (!cancelled) setOverview(data)
      })
      .catch((reason: unknown) => {
        if (!cancelled && !isCancel(reason)) {
          setError(errorMessage(reason))
          setOverview(null)
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
      controller.abort()
    }
  }, [projectId, reloadToken])

  const itemOptions = useMemo(() => {
    const values = new Map<string, string>()
    overview?.records.forEach((record) => record.items.forEach((item) => {
      values.set(item.id, item.name)
    }))
    return Array.from(values.entries()).map(([value, name]) => ({
      value,
      label: name ? `${value} ${name}` : value,
    }))
  }, [overview])

  const filtered = useMemo(() => (
    (overview?.records ?? []).filter((record) => {
      if (!includesKeyword(record, keyword.trim())) return false
      if (itemFilter && !record.items.some((item) => item.id === itemFilter)) return false
      if (fileFilter && record.file.status !== fileFilter) return false
      return true
    })
  ), [overview, keyword, itemFilter, fileFilter])

  const rowKey = (record: EvidenceRecord) => `${record.row_number}-${record.id}`
  const selected = overview?.records.find((record) => rowKey(record) === selectedKey) ?? null
  const hasFilters = Boolean(keyword || itemFilter || fileFilter)

  const clearFilters = () => {
    setKeyword('')
    setItemFilter('')
    setFileFilter('')
  }

  const columns: ColumnsType<EvidenceRecord> = [
    {
      title: '证据编号', dataIndex: 'id', width: 112, fixed: 'left',
      render: (value: string) => <span className={styles.mono}>{value || '未编号'}</span>,
    },
    {
      title: '证据名称', dataIndex: 'name', width: 230, ellipsis: true,
      render: (value: string, record) => value || `台账第 ${record.row_number} 行（未填名称）`,
    },
    {
      title: '证明事项', dataIndex: 'purpose', width: 260, ellipsis: true,
    },
    {
      title: '问题 / 事项', width: 230,
      render: (_, record) => (
        <div className={styles.linkStack}>
          <span>{record.issue_ids.join('、') || '未关联问题'}</span>
          <span className={styles.secondary}>
            {record.items.map((item) => item.id).join('、') || '未关联事项'}
          </span>
        </div>
      ),
    },
    {
      title: '底稿', dataIndex: 'workpaper_id', width: 104,
      render: (value: string) => value || '—',
    },
    {
      title: '完整性', dataIndex: 'completeness', width: 90,
      render: (value: string) => value ? (
        <Tag color={value === '缺失' ? 'orange' : value === '完整' ? 'green' : 'default'}>
          {value}
        </Tag>
      ) : '—',
    },
    {
      title: '文件状态', width: 150,
      render: (_, record) => <FileStatus file={record.file} />,
    },
    {
      title: '操作', width: 92, fixed: 'right',
      render: (_, record) => (
        <Button
          type="link"
          size="small"
          aria-label={`查看 ${record.id || `第${record.row_number}行`} 详情`}
          onClick={() => setSelectedKey(rowKey(record))}
        >
          详情
        </Button>
      ),
    },
  ]

  return (
    <section className={styles.panel} aria-label="案卷证据只读清单">
      <div className={styles.header}>
        <div>
          <div className={styles.eyebrow}>CASE EVIDENCE / 只读核对</div>
          <h2>案卷证据</h2>
          <p>以证据台账为清单，关联问题与事项，核对登记文件是否存在。不提供新增、上传或修改。</p>
        </div>
        <Button
          icon={<ReloadOutlined />}
          loading={loading}
          onClick={() => setReloadToken((value) => value + 1)}
        >
          重新读取
        </Button>
      </div>

      {error ? (
        <Alert
          type="error"
          showIcon
          message="证据清单读取失败"
          description={error}
          action={(
            <Button onClick={() => setReloadToken((value) => value + 1)}>
              重新读取证据台账
            </Button>
          )}
        />
      ) : null}

      {overview ? (
        <>
          <div className={styles.stats} aria-label="证据统计">
            <div><strong>{overview.summary.total}</strong><span>证据记录</span></div>
            <div><strong>{overview.summary.file_present}</strong><span>找到文件</span></div>
            <div><strong>{overview.summary.file_missing}</strong><span>登记文件未找到</span></div>
            <div><strong>{overview.summary.unresolved_issue_links}</strong><span>悬空问题关联</span></div>
          </div>

          {overview.empty_code ? (
            <Alert
              type="info"
              showIcon
              message="当前为零条证据记录"
              description={EMPTY_MESSAGES[overview.empty_code]}
            />
          ) : null}

          {overview.warnings.length ? (
            <Alert
              type="warning"
              showIcon
              message={`${overview.warnings.length} 条关联或读取提示`}
              description={(
                <ul className={styles.warningList}>
                  {overview.warnings.slice(0, 8).map((warning, index) => (
                    <li key={`${warning.code}-${warning.evidence_id}-${index}`}>{warning.message}</li>
                  ))}
                  {overview.warnings.length > 8 ? (
                    <li>另有 {overview.warnings.length - 8} 条，请在证据详情中逐项核对。</li>
                  ) : null}
                </ul>
              )}
            />
          ) : null}

          <div className={styles.filters}>
            <Input
              allowClear
              prefix={<SearchOutlined />}
              aria-label="搜索证据"
              placeholder="搜索编号、名称、证明事项、问题或事项"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
            <Select
              allowClear
              aria-label="按事项筛选"
              placeholder="全部关联事项"
              value={itemFilter || undefined}
              options={itemOptions}
              onChange={(value) => setItemFilter(value || '')}
              style={{ minWidth: 240 }}
            />
            <Select
              allowClear
              aria-label="按文件状态筛选"
              placeholder="全部文件状态"
              value={fileFilter || undefined}
              options={Object.entries(FILE_LABELS).map(([value, label]) => ({
                value, label: label.text,
              }))}
              onChange={(value) => setFileFilter(value || '')}
              style={{ minWidth: 180 }}
            />
            <Button disabled={!hasFilters} onClick={clearFilters}>清空筛选</Button>
            <span className={styles.count}>显示 {filtered.length} / {overview.records.length} 条</span>
          </div>

          <Table<EvidenceRecord>
            rowKey={rowKey}
            columns={columns}
            dataSource={filtered}
            loading={loading}
            size="small"
            scroll={{ x: 1298 }}
            pagination={{ pageSize: 20, showSizeChanger: false, showTotal: (total) => `本页 ${total} 条` }}
            locale={{
              emptyText: hasFilters
                ? <Empty description="没有符合当前筛选条件的证据" />
                : <Empty description="暂无证据记录" />,
            }}
            onRow={(record) => ({
              onDoubleClick: () => setSelectedKey(rowKey(record)),
            })}
          />
        </>
      ) : null}

      <Drawer
        title={`证据详情 ${selected?.id || ''}`}
        open={Boolean(selected)}
        width={620}
        onClose={() => setSelectedKey(null)}
        destroyOnHidden
      >
        {selected ? (
          <div className={styles.detail}>
            <section>
              <h3>{selected.name || `台账第 ${selected.row_number} 行`}</h3>
              <Space wrap>
                <Tag>{selected.category || '未填分类'}</Tag>
                <Tag>{selected.attachment_type || '未填附件类型'}</Tag>
                <Tag color={selected.completeness === '缺失' ? 'orange' : 'default'}>
                  完整性：{selected.completeness || '未填'}
                </Tag>
              </Space>
              <dl>
                <dt>证明事项</dt><dd>{selected.purpose || '—'}</dd>
                <dt>针对性</dt><dd>{selected.relevance || '—'}</dd>
                <dt>取证方式 / 来源</dt>
                <dd>{selected.values['取证方式'] || '—'} / {selected.values['证据来源'] || '—'}</dd>
                <dt>取得时间</dt><dd>{selected.obtained_at || '—'}</dd>
                <dt>底稿编号</dt><dd>{selected.workpaper_id || '—'}</dd>
              </dl>
            </section>

            <section>
              <h3>问题与事项定位</h3>
              {selected.issues.length ? selected.issues.map((issue) => (
                <div className={styles.linkCard} key={issue.id}>
                  <strong>{issue.id}</strong>
                  <span>{issue.status === 'missing' ? '问题台账中不存在该编号' : issue.title || '未填写问题标题'}</span>
                </div>
              )) : <p className={styles.secondary}>未关联问题；可核对问题台账中的“证据编号”反填关系。</p>}
              {selected.items.map((item) => (
                <div className={styles.linkCard} key={item.id}>
                  <div>
                    <strong>{item.id}</strong>
                    <span>{item.status === 'missing' ? '事项清单中不存在该编号' : item.name || '未填写事项名称'}</span>
                  </div>
                  {item.status === 'found' ? (
                    <Button
                      size="small"
                      onClick={() => {
                        setItemFilter(item.id)
                        setSelectedKey(null)
                      }}
                    >
                      按事项 {item.id} 筛选
                    </Button>
                  ) : null}
                </div>
              ))}
            </section>

            <section>
              <h3>文件核对</h3>
              <FileStatus file={selected.file} />
              <p>{selected.file.message || '仅核对文件是否存在，不提供在线打开或下载。'}</p>
              {selected.file.path ? <code className={styles.path}>{selected.file.path}</code> : null}
              {selected.file.status === 'present' && selected.file.path ? (
                <div style={{ marginTop: 10 }}>
                  <MaskedExportPanel
                    projectId={projectId}
                    sourcePath={selected.file.path}
                    sourceName={selected.file.path.split('/').pop() || selected.id}
                  />
                </div>
              ) : null}
              {selected.file.candidates?.length ? (
                <ul className={styles.candidates}>
                  {selected.file.candidates.map((path) => <li key={path}><code>{path}</code></li>)}
                </ul>
              ) : null}
            </section>

            <section>
              <h3>台账原始字段</h3>
              <dl className={styles.rawFields}>
                {Object.entries(selected.values).map(([key, value]) => (
                  <div key={key}>
                    <dt>{key}</dt><dd>{value || '—'}</dd>
                  </div>
                ))}
              </dl>
            </section>
          </div>
        ) : null}
      </Drawer>
    </section>
  )
}
