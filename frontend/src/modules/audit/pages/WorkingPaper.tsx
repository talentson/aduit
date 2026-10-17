import { useState, useEffect } from 'react'
import {
  Card,
  Button,
  Space,
  Modal,
  Input,
  Select,
  message,
  Popconfirm,
  Descriptions,
  Divider,
  Tag,
  Tabs,
} from 'antd'
import {
  FileTextOutlined,
  EditOutlined,
  DeleteOutlined,
  EyeOutlined,
  SyncOutlined,
  LinkOutlined,
} from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { workingPaperAPI, auditAPI } from '../../../api'
import { PageHeader, DataTable, PageSkeleton } from '../../../components/common'
import type { DataTableColumn } from '../../../components/common/DataTable'
import styles from './WorkingPaper.module.css'

const { TextArea } = Input

/** 工作底稿数据 — 匹配后端 WorkPaperResponse */
interface WorkPaperItem {
  id: string
  project_id: string
  title: string
  objective: string
  procedures: string[]
  findings: Record<string, unknown>[]
  conclusion: string
  status: string
  prepared_by: string | null
  reviewed_by: string | null
  review_note: string
  format: string
  content: string
  byte_size: number
  version: number
  created_at: string | null
  updated_at: string | null
}

/** 关联取证单数据 */
interface LinkedEvidence {
  id: string
  issue: string
  amount: number | null
  status: string
  created_at: string | null
  regulation_basis?: string | null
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
    // 转义 HTML 特殊字符
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
  // 标题
  html = html.replace(/^### (.+)$/gm, '<h3>$1</h3>')
  html = html.replace(/^## (.+)$/gm, '<h2>$1</h2>')
  html = html.replace(/^# (.+)$/gm, '<h1>$1</h1>')
  // 粗体
  html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
  // 行内代码
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>')
  // 引用
  html = html.replace(/^&gt; (.+)$/gm, '<blockquote>$1</blockquote>')
  // 无序列表
  html = html.replace(/^- (.+)$/gm, '<li>$1</li>')
  // 有序列表
  html = html.replace(/^(\d+)\. (.+)$/gm, '<li>$2</li>')
  // 段落（连续空行分段）
  html = html.replace(/\n{2,}/g, '</p><p>')
  // 换行
  html = html.replace(/\n/g, '<br/>')
  // 包裹在段落中
  html = `<p>${html}</p>`
  // 清理空段落
  html = html.replace(/<p>\s*<\/p>/g, '')
  return html
}

export default function WorkingPaper() {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<WorkPaperItem[]>([])
  const [detailVisible, setDetailVisible] = useState(false)
  const [editVisible, setEditVisible] = useState(false)
  const [selectedItem, setSelectedItem] = useState<WorkPaperItem | null>(null)
  const [linkedEvidences, setLinkedEvidences] = useState<LinkedEvidence[]>([])
  const [evidencesLoading, setEvidencesLoading] = useState(false)
  const [editContent, setEditContent] = useState('')
  const [editMode, setEditMode] = useState<'edit' | 'preview'>('edit')
  const [editTitle, setEditTitle] = useState('')
  const [saving, setSaving] = useState(false)
  const [projects, setProjects] = useState<{ id: string; name: string }[]>([])
  const [selectedProjectId, setSelectedProjectId] = useState<string | undefined>()

  useEffect(() => {
    fetchProjects()
  }, [])

  const fetchProjects = async () => {
    try {
      const response = await auditAPI.list({ page: 1, page_size: 100 })
      const items = ((response as any)?.data?.items || (response as any)?.items || []) as any[]
      const projectList = items.map((p: any) => ({ id: p.id, name: p.name }))
      setProjects(projectList)
      if (projectList.length > 0 && !selectedProjectId) {
        setSelectedProjectId(projectList[0]!.id)
      }
    } catch {
      setProjects([])
    }
  }

  useEffect(() => {
    if (selectedProjectId) {
      fetchData(selectedProjectId)
    } else {
      setData([])
    }
  }, [selectedProjectId])

  const fetchData = async (projectId: string) => {
    setLoading(true)
    try {
      const response = await workingPaperAPI.list(projectId)
      const papers = (response as any)?.data?.items || (response as any)?.data || response || []
      setData(Array.isArray(papers) ? papers : [])
    } catch {
      message.error('获取工作底稿列表失败')
      setData([])
    } finally {
      setLoading(false)
    }
  }

  /** 查看详情 — 同时加载关联取证单 */
  const handleView = async (record: WorkPaperItem) => {
    setSelectedItem(record)
    setDetailVisible(true)
    // 加载关联取证单
    setEvidencesLoading(true)
    setLinkedEvidences([])
    try {
      const resp = await workingPaperAPI.listEvidences(record.id) as any
      const items = resp?.data?.items || resp?.items || resp?.data || []
      setLinkedEvidences(Array.isArray(items) ? items : [])
    } catch {
      setLinkedEvidences([])
    } finally {
      setEvidencesLoading(false)
    }
  }

  /** 编辑工作底稿 */
  const handleEdit = (record: WorkPaperItem) => {
    setSelectedItem(record)
    setEditTitle(record.title)
    setEditContent(record.content || '')
    setEditMode('edit')
    setEditVisible(true)
  }

  /** 保存编辑 */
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
      if (selectedProjectId) fetchData(selectedProjectId)
    } catch {
      message.error('保存失败')
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await workingPaperAPI.delete(id)
      message.success('删除成功')
      if (selectedProjectId) fetchData(selectedProjectId)
    } catch {
      message.error('删除失败')
    }
  }

  /** 跳转到取证单页面 */
  const goToForensics = () => {
    navigate('/forensics')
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
          <Button type="link" size="small" icon={<EyeOutlined />} onClick={() => handleView(record)}>
            查看
          </Button>
          <Button type="link" size="small" icon={<EditOutlined />} onClick={() => handleEdit(record)}>
            编辑
          </Button>
          <Popconfirm title="确认删除此工作底稿?" onConfirm={() => handleDelete(record.id)}>
            <Button type="link" size="small" danger icon={<DeleteOutlined />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  if (loading && data.length === 0) {
    return <PageSkeleton layout="table" headerTitle="审计工作底稿" />
  }

  return (
    <div className={styles.container}>
      <PageHeader
        title="审计工作底稿"
        extra={
          <Space>
            <Select
              placeholder="选择审计项目"
              style={{ width: 240 }}
              value={selectedProjectId}
              onChange={(v) => setSelectedProjectId(v)}
              options={projects.map(p => ({ value: p.id, label: p.name }))}
              showSearch
              optionFilterProp="label"
            />
            <Button icon={<SyncOutlined />} onClick={() => selectedProjectId && fetchData(selectedProjectId)} disabled={!selectedProjectId}>
              刷新
            </Button>
          </Space>
        }
      />

      <div className={styles.section}>
        <Card>
          <DataTable<WorkPaperItem>
            columns={columns}
            data={data}
            loading={loading}
            pagination={{
              pageSize: 10,
              showSizeChanger: true,
              showQuickJumper: true,
              showTotal: (total: number) => `共 ${total} 条`,
            }}
          />
        </Card>
      </div>

      {/* ─── 详情弹窗 ─── */}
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

            {/* 关联取证单区域 */}
            <Divider orientation="left">
              <LinkOutlined /> 关联取证单
            </Divider>
            {evidencesLoading ? (
              <p>加载中...</p>
            ) : linkedEvidences.length > 0 ? (
              <div>
                {linkedEvidences.map((ev, _idx) => (
                  <Card key={ev.id} size="small" style={{ marginBottom: 8, background: '#fafafa' }}>
                    <Descriptions column={2} size="small">
                      <Descriptions.Item label="取证单ID">
                        <Button type="link" size="small" onClick={goToForensics}>
                          {ev.id?.slice(0, 8)}
                        </Button>
                      </Descriptions.Item>
                      <Descriptions.Item label="状态">
                        <Tag>{ev.status}</Tag>
                      </Descriptions.Item>
                      <Descriptions.Item label="问题描述" span={2}>
                        {ev.issue || '-'}
                      </Descriptions.Item>
                      <Descriptions.Item label="法规依据">
                        {(ev as any).regulation_basis || '-'}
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

            {/* 工作底稿内容预览 */}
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

      {/* ─── 编辑弹窗 ─── */}
      <Modal
        title="编辑工作底稿"
        open={editVisible}
        onCancel={() => setEditVisible(false)}
        width={900}
        footer={[
          <Button key="cancel" onClick={() => setEditVisible(false)}>取消</Button>,
          <Button key="save" type="primary" loading={saving} onClick={handleSave}>保存</Button>,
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
