import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Button,
  Card,
  Checkbox,
  Divider,
  Descriptions,
  Form,
  Input,
  Modal,
  Popconfirm,
  Space,
  Tag,
  Tabs,
  message,
} from 'antd'
import {
  FileTextOutlined,
  EditOutlined,
  DeleteOutlined,
  EyeOutlined,
  SyncOutlined,
  LinkOutlined,
} from '@ant-design/icons'
import { workingPaperAPI, forensicsAPI } from '../../../api'
import { DataTable } from '../../../components/common'
import type { DataTableColumn } from '../../../components/common/DataTable'
import { parseError } from '../../../utils/errorHandler'

const { TextArea } = Input

export interface WorkPaperItem {
  id: string
  project_id: string
  title: string
  objective?: string
  procedures?: string[]
  findings?: Record<string, unknown>[]
  conclusion?: string
  status: string
  prepared_by?: string | null
  reviewed_by?: string | null
  review_note?: string
  format?: string
  content?: string
  byte_size?: number
  version?: number
  created_at: string | null
  updated_at?: string | null
}

interface LinkedEvidence {
  id: string
  issue: string
  amount: number | null
  status: string
  created_at: string | null
  regulation_basis?: string | null
}

interface ProjectEvidence {
  id: string
  project_id: string
  issue: string
  status: string
  created_at: string
}

const statusMap: Record<string, { color: string; text: string }> = {
  draft: { color: 'default', text: '草稿' },
  in_review: { color: 'processing', text: '审核中' },
  approved: { color: 'success', text: '已通过' },
  rejected: { color: 'error', text: '已驳回' },
  archived: { color: 'default', text: '已归档' },
}

/** 简易 Markdown → HTML 转换（不引入额外依赖） */
function simpleMarkdownToHtml(md: string): string {
  if (!md) return ''
  let html = md
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
  html = html.replace(/^### (.+)$/gm, '<h3>$1</h3>')
  html = html.replace(/^## (.+)$/gm, '<h2>$1</h2>')
  html = html.replace(/^# (.+)$/gm, '<h1>$1</h1>')
  html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>')
  html = html.replace(/^&gt; (.+)$/gm, '<blockquote>$1</blockquote>')
  html = html.replace(/^- (.+)$/gm, '<li>$1</li>')
  html = html.replace(/^(\d+)\. (.+)$/gm, '<li>$2</li>')
  html = html.replace(/\n{2,}/g, '</p><p>')
  html = html.replace(/\n/g, '<br/>')
  html = `<p>${html}</p>`
  html = html.replace(/<p>\s*<\/p>/g, '')
  return html
}

function loadErrorMessage(err: unknown): string {
  if (err instanceof Error) return parseError(err).message
  if (
    typeof err === 'object' &&
    err &&
    'message' in err &&
    typeof (err as { message: unknown }).message === 'string' &&
    (err as { message: string }).message.trim()
  ) {
    return (err as { message: string }).message.trim()
  }
  return parseError(err).message
}

function asItemList<T>(response: unknown): T[] {
  if (Array.isArray(response)) return response as T[]
  if (response && typeof response === 'object') {
    const r = response as { items?: T[]; data?: { items?: T[] } | T[] }
    if (Array.isArray(r.items)) return r.items
    if (Array.isArray(r.data)) return r.data
    if (r.data && typeof r.data === 'object' && Array.isArray((r.data as { items?: T[] }).items)) {
      return (r.data as { items: T[] }).items
    }
  }
  return []
}

export const MULTI_EVIDENCE_GAP =
  '现有 POST /workpapers/generate-from-forensics 只接受单个 forensics_id；第一期向导在用户勾选一条时调用 generateFromForensics(id, \'default\')，勾选多条时仍用 create({ project_id, title }) 完成底稿保存，并继续展示已取证列表，不写入多对多关联。'

export interface WorkpaperPanelProps {
  projectId: string
  onDirtyChange?: (dirty: boolean) => void
  showSizeChanger?: boolean
}

export default function WorkpaperPanel({
  projectId,
  onDirtyChange,
  showSizeChanger = true,
}: WorkpaperPanelProps) {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<WorkPaperItem[]>([])
  const [evidences, setEvidences] = useState<ProjectEvidence[]>([])
  const [selectedEvidenceIds, setSelectedEvidenceIds] = useState<string[]>([])
  const [detailVisible, setDetailVisible] = useState(false)
  const [editVisible, setEditVisible] = useState(false)
  const [createVisible, setCreateVisible] = useState(false)
  const [selectedItem, setSelectedItem] = useState<WorkPaperItem | null>(null)
  const [linkedEvidences, setLinkedEvidences] = useState<LinkedEvidence[]>([])
  const [evidencesLoading, setEvidencesLoading] = useState(false)
  const [editContent, setEditContent] = useState('')
  const [editMode, setEditMode] = useState<'edit' | 'preview'>('edit')
  const [editTitle, setEditTitle] = useState('')
  const [saving, setSaving] = useState(false)
  const [form] = Form.useForm()

  const onDirtyChangeRef = useRef(onDirtyChange)
  onDirtyChangeRef.current = onDirtyChange

  const fetchPapers = useCallback(async () => {
    setLoading(true)
    try {
      const response = await workingPaperAPI.list(projectId, {})
      setData(asItemList<WorkPaperItem>(response))
    } catch (err: unknown) {
      message.error(loadErrorMessage(err) || '获取工作底稿列表失败')
      setData([])
    } finally {
      setLoading(false)
    }
  }, [projectId])

  const fetchEvidences = useCallback(async () => {
    try {
      const response = await forensicsAPI.list(projectId, {})
      setEvidences(asItemList<ProjectEvidence>(response))
    } catch {
      setEvidences([])
    }
  }, [projectId])

  useEffect(() => {
    setSelectedEvidenceIds([])
    void fetchPapers()
    void fetchEvidences()
  }, [fetchPapers, fetchEvidences])

  const handleView = async (record: WorkPaperItem) => {
    setSelectedItem(record)
    setDetailVisible(true)
    setEvidencesLoading(true)
    setLinkedEvidences([])
    try {
      const resp = await workingPaperAPI.listEvidences(record.id)
      setLinkedEvidences(asItemList<LinkedEvidence>(resp))
    } catch {
      setLinkedEvidences([])
    } finally {
      setEvidencesLoading(false)
    }
  }

  const handleEdit = (record: WorkPaperItem) => {
    setSelectedItem(record)
    setEditTitle(record.title)
    setEditContent(record.content || '')
    setEditMode('edit')
    setEditVisible(true)
    onDirtyChangeRef.current?.(true)
  }

  const closeEdit = () => {
    setEditVisible(false)
    onDirtyChangeRef.current?.(false)
  }

  const handleSave = async () => {
    if (!selectedItem) return
    setSaving(true)
    try {
      await workingPaperAPI.update(selectedItem.id, {
        title: editTitle,
        content: editContent,
        conclusion: selectedItem.conclusion,
      })
      message.success('保存成功')
      setEditVisible(false)
      onDirtyChangeRef.current?.(false)
      await fetchPapers()
    } catch (err: unknown) {
      message.error(loadErrorMessage(err) || '保存失败')
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await workingPaperAPI.delete(id)
      message.success('删除成功')
      await fetchPapers()
    } catch (err: unknown) {
      message.error(loadErrorMessage(err) || '删除失败')
    }
  }

  const closeCreate = () => {
    setCreateVisible(false)
    form.resetFields()
    onDirtyChangeRef.current?.(false)
  }

  const openCreateForm = () => {
    form.resetFields()
    setCreateVisible(true)
    onDirtyChangeRef.current?.(true)
  }

  const handleNewClick = async () => {
    if (selectedEvidenceIds.length === 1) {
      const id = selectedEvidenceIds[0]!
      try {
        await workingPaperAPI.generateFromForensics(id, 'default', {})
        message.success('已从取证生成底稿')
        await fetchPapers()
      } catch (err: unknown) {
        message.error(loadErrorMessage(err) || '生成底稿失败')
      }
      return
    }
    openCreateForm()
  }

  const handleCreate = async () => {
    try {
      const values = await form.validateFields()
      await workingPaperAPI.create({ project_id: projectId, title: values.title }, {})
      message.success('创建成功')
      closeCreate()
      await fetchPapers()
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'errorFields' in err) return
      message.error(loadErrorMessage(err) || '创建失败')
    }
  }

  const columns: DataTableColumn<WorkPaperItem>[] = [
    {
      title: '标题',
      dataIndex: 'title',
      key: 'title',
      ellipsis: true,
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => {
        const s = statusMap[status] || { color: 'default', text: status }
        return <Tag color={s.color}>{s.text}</Tag>
      },
    },
    {
      title: '版本',
      dataIndex: 'version',
      key: 'version',
      width: 70,
      render: (v: number) => `v${v || 1}`,
    },
    {
      title: '格式',
      dataIndex: 'format',
      key: 'format',
      width: 80,
      render: (format: string) => <Tag>{format || 'markdown'}</Tag>,
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 160,
      render: (text: string) => text ? new Date(text).toLocaleString() : '-',
    },
    {
      title: '操作',
      key: 'action',
      width: 200,
      render: (_: unknown, record: WorkPaperItem) => (
        <Space size="small">
          <Button type="link" size="small" icon={<EyeOutlined />} onClick={() => void handleView(record)}>
            查看
          </Button>
          <Button type="link" size="small" icon={<EditOutlined />} onClick={() => handleEdit(record)}>
            编辑
          </Button>
          <Popconfirm title="确认删除此工作底稿?" onConfirm={() => void handleDelete(record.id)}>
            <Button type="link" size="small" danger icon={<DeleteOutlined />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  return (
    <div>
      <Space style={{ marginBottom: 16 }}>
        <Button icon={<SyncOutlined />} onClick={() => { void fetchPapers(); void fetchEvidences() }}>
          刷新
        </Button>
        <Button type="primary" onClick={() => void handleNewClick()}>
          新建底稿
        </Button>
      </Space>

      <div style={{ marginBottom: 16 }}>
        <div style={{ fontWeight: 500, marginBottom: 8 }}>已取证</div>
        {evidences.length === 0 ? (
          <div style={{ color: '#999' }}>当前项目暂无已列出的取证</div>
        ) : (
          <Space direction="vertical">
            {evidences.map((ev) => (
              <Checkbox
                key={ev.id}
                checked={selectedEvidenceIds.includes(ev.id)}
                onChange={(e) => {
                  setSelectedEvidenceIds((prev) =>
                    e.target.checked ? [...prev, ev.id] : prev.filter((id) => id !== ev.id),
                  )
                }}
              >
                {ev.issue}
              </Checkbox>
            ))}
          </Space>
        )}
      </div>

      <Card>
        <DataTable<WorkPaperItem>
          columns={columns}
          data={data}
          loading={loading}
          pagination={{
            pageSize: 10,
            showSizeChanger,
            showQuickJumper: true,
            showTotal: (total: number) => `共 ${total} 条`,
          }}
        />
      </Card>

      <Modal
        title="新建底稿"
        open={createVisible}
        onOk={() => void handleCreate()}
        onCancel={closeCreate}
        okText="确定"
        destroyOnHidden
      >
        <Form form={form} layout="vertical" preserve={false}>
          <Form.Item name="title" label="标题" rules={[{ required: true, message: '请输入标题' }]}>
            <Input />
          </Form.Item>
        </Form>
        {selectedEvidenceIds.length > 1 ? <div>{MULTI_EVIDENCE_GAP}</div> : null}
      </Modal>

      <Modal
        title="工作底稿详情"
        open={detailVisible}
        onCancel={() => setDetailVisible(false)}
        footer={[
          <Button key="close" onClick={() => setDetailVisible(false)}>关闭</Button>,
        ]}
        width={900}
      >
        {selectedItem && (
          <div>
            <Descriptions bordered column={2} style={{ marginBottom: 16 }}>
              <Descriptions.Item label="底稿ID">{selectedItem.id?.slice(0, 8)}</Descriptions.Item>
              <Descriptions.Item label="标题" span={3}>{selectedItem.title}</Descriptions.Item>
              <Descriptions.Item label="状态">
                <Tag color={statusMap[selectedItem.status]?.color ?? 'default'}>
                  {statusMap[selectedItem.status]?.text ?? selectedItem.status}
                </Tag>
              </Descriptions.Item>
              <Descriptions.Item label="版本">v{selectedItem.version}</Descriptions.Item>
              <Descriptions.Item label="创建时间">{selectedItem.created_at ? new Date(selectedItem.created_at).toLocaleString() : '-'}</Descriptions.Item>
              <Descriptions.Item label="更新时间">{selectedItem.updated_at ? new Date(selectedItem.updated_at).toLocaleString() : '-'}</Descriptions.Item>
            </Descriptions>

            <Divider orientation="left">
              <LinkOutlined /> 关联取证单
            </Divider>
            {evidencesLoading ? (
              <p>加载中...</p>
            ) : linkedEvidences.length > 0 ? (
              <div>
                {linkedEvidences.map((ev) => (
                  <Card key={ev.id} size="small" style={{ marginBottom: 8, background: '#fafafa' }}>
                    <Descriptions column={2} size="small">
                      <Descriptions.Item label="取证单ID">
                        {ev.id?.slice(0, 8)}
                      </Descriptions.Item>
                      <Descriptions.Item label="状态">
                        <Tag>{ev.status}</Tag>
                      </Descriptions.Item>
                      <Descriptions.Item label="问题描述" span={2}>
                        {ev.issue || '-'}
                      </Descriptions.Item>
                      <Descriptions.Item label="法规依据">
                        {ev.regulation_basis || '-'}
                      </Descriptions.Item>
                      <Descriptions.Item label="涉及金额">
                        {ev.amount != null ? `¥ ${ev.amount.toLocaleString()}` : '-'}
                      </Descriptions.Item>
                    </Descriptions>
                  </Card>
                ))}
              </div>
            ) : (
              <p style={{ color: '#999' }}>暂无关联取证单</p>
            )}

            <Divider orientation="left">
              <FileTextOutlined /> 底稿内容
            </Divider>
            <Card size="small" style={{ background: '#fafafa', maxHeight: 400, overflow: 'auto' }}>
              <div
                dangerouslySetInnerHTML={{ __html: simpleMarkdownToHtml(selectedItem.content || '') }}
              />
            </Card>
          </div>
        )}
      </Modal>

      <Modal
        title="编辑工作底稿"
        open={editVisible}
        onCancel={closeEdit}
        width={900}
        footer={[
          <Button key="cancel" onClick={closeEdit}>取消</Button>,
          <Button key="save" type="primary" loading={saving} onClick={() => void handleSave()}>保存</Button>,
        ]}
      >
        {selectedItem && (
          <div>
            <div style={{ marginBottom: 12 }}>
              <span style={{ marginRight: 8, fontWeight: 500 }}>标题：</span>
              <Input
                value={editTitle}
                onChange={(e) => setEditTitle(e.target.value)}
                style={{ width: 'calc(100% - 60px)' }}
                placeholder="工作底稿标题"
              />
            </div>

            <Tabs
              activeKey={editMode}
              onChange={(key) => setEditMode(key as 'edit' | 'preview')}
              items={[
                {
                  key: 'edit',
                  label: '编辑',
                  children: (
                    <TextArea
                      value={editContent}
                      onChange={(e) => setEditContent(e.target.value)}
                      rows={20}
                      style={{ fontFamily: 'monospace', fontSize: 13 }}
                      placeholder="请编辑 Markdown 内容..."
                    />
                  ),
                },
                {
                  key: 'preview',
                  label: '预览',
                  children: (
                    <Card
                      size="small"
                      style={{ background: '#fafafa', minHeight: 400, maxHeight: 500, overflow: 'auto' }}
                    >
                      <div
                        dangerouslySetInnerHTML={{ __html: simpleMarkdownToHtml(editContent) }}
                      />
                    </Card>
                  ),
                },
              ]}
            />
          </div>
        )}
      </Modal>
    </div>
  )
}
