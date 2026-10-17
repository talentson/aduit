import { useState, useEffect } from 'react'
import {
  Card,
  Button,
  Space,
  Modal,
  Form,
  Input,
  Select,
  InputNumber,
  message,
  Popconfirm,
  Descriptions,
  Tag,
  Spin,
} from 'antd'
import {
  PlusOutlined,
  EditOutlined,
  DeleteOutlined,
  EyeOutlined,
  SearchOutlined,
  SyncOutlined,
  ExperimentOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  SendOutlined,
} from '@ant-design/icons'
import { forensicsAPI, auditAPI } from '../../../api'
import { PageHeader, DataTable, PageSkeleton } from '../../../components/common'
import type { DataTableColumn } from '../../../components/common/DataTable'
import styles from './Forensics.module.css'

const { TextArea } = Input

interface EvidenceItem {
  id: string
  project_id: string
  issue: string
  basic_situation?: string
  regulation_basis: string | null
  amount: number | null
  severity?: string
  source_doc?: string
  status: string
  created_at: string
}

const statusMap: Record<string, { color: string; text: string }> = {
  draft: { color: 'default', text: '草稿' },
  pending: { color: 'processing', text: '待复核' },
  reviewed: { color: 'success', text: '已复核' },
  confirmed: { color: 'gold', text: '已确认' },
}

const severityMap: Record<string, { color: string; text: string }> = {
  high: { color: 'red', text: '重大' },
  medium: { color: 'orange', text: '重要' },
  low: { color: 'gold', text: '一般' },
}

export default function Forensics() {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<EvidenceItem[]>([])
  const [total, setTotal] = useState(0)
  const [modalVisible, setModalVisible] = useState(false)
  const [detailVisible, setDetailVisible] = useState(false)
  const [selectedItem, setSelectedItem] = useState<EvidenceItem | null>(null)
  const [form] = Form.useForm()
  const [searchText, setSearchText] = useState('')
  const [statusFilter, setStatusFilter] = useState<string | undefined>()
  const [projects, setProjects] = useState<{ id: string; name: string }[]>([])
  const [selectedProjectId, setSelectedProjectId] = useState<string | undefined>()
  const [projectMap, setProjectMap] = useState<Record<string, string>>({})

  // AI生成相关状态
  const [aiModalVisible, setAiModalVisible] = useState(false)
  const [aiGenerating, setAiGenerating] = useState(false)

  // 驳回弹窗相关状态
  const [rejectModalVisible, setRejectModalVisible] = useState(false)
  const [rejectingItem, setRejectingItem] = useState<EvidenceItem | null>(null)
  const [rejectReason, setRejectReason] = useState('')

  useEffect(() => {
    fetchProjects()
  }, [])

  const fetchProjects = async () => {
    try {
      const response = await auditAPI.list({ page: 1, page_size: 100 }) as any
      const items = Array.isArray(response?.items) ? response.items
        : Array.isArray(response?.data?.items) ? response.data.items
        : Array.isArray(response) ? response : []
      const projectList = items.map((p: any) => ({ id: p.id, name: p.name || p.project_name || '' }))
      setProjects(projectList)
      const map: Record<string, string> = {}
      projectList.forEach((p: any) => { map[p.id] = p.name })
      setProjectMap(map)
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
      setTotal(0)
    }
  }, [selectedProjectId])

  const fetchData = async (projectId: string) => {
    setLoading(true)
    try {
      const response = await forensicsAPI.list(projectId) as any
      const result = response?.items || response?.data?.items || (Array.isArray(response) ? response : [])
      const totalCount = response?.total ?? (Array.isArray(result) ? result.length : 0)
      const list = Array.isArray(result) ? result : []
      setData(list)
      setTotal(totalCount)
    } catch {
      message.error('获取取证单列表失败')
      setData([])
      setTotal(0)
    } finally {
      setLoading(false)
    }
  }

  const handleCreate = () => {
    setSelectedItem(null)
    form.resetFields()
    setModalVisible(true)
  }

  const handleEdit = (record: EvidenceItem) => {
    // 已确认状态不可编辑，只能查看
    if (record.status === 'confirmed') {
      handleView(record)
      return
    }
    setSelectedItem(record)
    form.setFieldsValue({
      issue: record.issue,
      basic_situation: record.basic_situation,
      regulation_basis: record.regulation_basis,
      amount: record.amount,
    })
    setModalVisible(true)
  }

  const handleView = (record: EvidenceItem) => {
    setSelectedItem(record)
    setDetailVisible(true)
  }

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields()
      if (!selectedProjectId) {
        message.warning('请先选择审计项目')
        return
      }
      const payload = {
        issue: values.issue,
        basic_situation: values.basic_situation || null,
        regulation_basis: values.regulation_basis || null,
        amount: values.amount != null ? Number(values.amount) : null,
      }
      if (selectedItem) {
        await forensicsAPI.update(selectedItem.id, payload)
        message.success('更新成功')
      } else {
        await forensicsAPI.create(selectedProjectId, payload)
        message.success('创建成功')
      }
      setModalVisible(false)
      form.resetFields()
      fetchData(selectedProjectId)
    } catch (err: any) {
      if (err?.errorFields) return
      console.error('[取证单] 操作失败:', err)
      message.error(err?.message || '操作失败')
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await forensicsAPI.delete(id)
      message.success('删除成功')
      if (selectedProjectId) fetchData(selectedProjectId)
    } catch {
      message.error('删除失败')
    }
  }

  const handleGenerateLegal = async (record: EvidenceItem) => {
    try {
      await forensicsAPI.generateLegalProvisions(record.id)
      message.success('法规定性生成成功')
    } catch {
      message.error('生成失败')
    }
  }

  // AI自动生成取证单
  const handleAIGenerate = async () => {
    if (!selectedProjectId) {
      message.warning('请先选择审计项目')
      return
    }
    setAiGenerating(true)
    try {
      await forensicsAPI.aiGenerate(selectedProjectId)
      message.success('AI取证单生成完成')
      setAiModalVisible(false)
      fetchData(selectedProjectId)
    } catch (err: any) {
      message.error(err?.message || 'AI生成失败')
    } finally {
      setAiGenerating(false)
    }
  }

  // 提交复核 (draft → pending)
  const handleReview = async (record: EvidenceItem) => {
    try {
      await forensicsAPI.review(record.id)
      message.success('已提交复核')
      if (selectedProjectId) fetchData(selectedProjectId)
    } catch (err: any) {
      message.error(err?.message || '提交复核失败')
    }
  }

  // 复核通过 (pending → confirmed)
  const handleConfirm = async (record: EvidenceItem) => {
    try {
      await forensicsAPI.confirm(record.id)
      message.success('复核通过')
      if (selectedProjectId) fetchData(selectedProjectId)
    } catch (err: any) {
      message.error(err?.message || '复核通过失败')
    }
  }

  // 驳回 (pending → draft)
  const showRejectModal = (record: EvidenceItem) => {
    setRejectingItem(record)
    setRejectReason('')
    setRejectModalVisible(true)
  }

  const handleReject = async () => {
    if (!rejectingItem) return
    try {
      await forensicsAPI.reject(rejectingItem.id, rejectReason || undefined)
      message.success('已驳回')
      setRejectModalVisible(false)
      setRejectingItem(null)
      setRejectReason('')
      if (selectedProjectId) fetchData(selectedProjectId)
    } catch (err: any) {
      message.error(err?.message || '驳回失败')
    }
  }

  const filteredData = data.filter(item => {
    const matchesSearch = searchText === '' ||
      (item.issue || '').includes(searchText) ||
      (item.regulation_basis || '').includes(searchText)
    const matchesStatus = !statusFilter || item.status === statusFilter
    return matchesSearch && matchesStatus
  })

  // 根据状态渲染操作按钮
  const renderActions = (record: EvidenceItem) => {
    const status = record.status
    if (status === 'draft') {
      return (
        <Space size="small">
          <Button type="link" size="small" icon={<EditOutlined />} onClick={() => handleEdit(record)}>
            编辑
          </Button>
          <Popconfirm title="确认提交复核？" onConfirm={() => handleReview(record)}>
            <Button type="link" size="small" icon={<SendOutlined />}>
              提交复核
            </Button>
          </Popconfirm>
          <Popconfirm title="确认删除？" onConfirm={() => handleDelete(record.id)}>
            <Button type="link" size="small" danger icon={<DeleteOutlined />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      )
    }
    if (status === 'pending') {
      return (
        <Space size="small">
          <Button type="link" size="small" icon={<EyeOutlined />} onClick={() => handleView(record)}>
            查看
          </Button>
          <Popconfirm title="确认复核通过？" onConfirm={() => handleConfirm(record)}>
            <Button type="link" size="small" style={{ color: '#52c41a' }} icon={<CheckCircleOutlined />}>
              复核通过
            </Button>
          </Popconfirm>
          <Button type="link" size="small" danger icon={<CloseCircleOutlined />} onClick={() => showRejectModal(record)}>
            驳回
          </Button>
        </Space>
      )
    }
    // confirmed 或其他已终态状态
    return (
      <Space size="small">
        <Button type="link" size="small" icon={<EyeOutlined />} onClick={() => handleView(record)}>
          查看
        </Button>
      </Space>
    )
  }

  const columns: DataTableColumn<EvidenceItem>[] = [
    {
      title: 'ID',
      dataIndex: 'id',
      key: 'id',
      width: 100,
      ellipsis: true,
      render: (id: string) => <span style={{ fontFamily: 'monospace', fontSize: 12 }}>{id?.slice(0, 8)}</span>,
    },
    {
      title: '所属项目',
      key: 'project_name',
      width: 150,
      ellipsis: true,
      render: (_: unknown, record: EvidenceItem) => (
        <span>{projectMap[record.project_id] || record.project_id?.slice(0, 8)}</span>
      ),
    },
    {
      title: '问题描述',
      dataIndex: 'issue',
      key: 'issue',
      ellipsis: true,
    },
    {
      title: '法规依据',
      dataIndex: 'regulation_basis',
      key: 'regulation_basis',
      width: 150,
      ellipsis: true,
      render: (text: string | null) => text || <span style={{ color: '#999' }}>-</span>,
    },
    {
      title: '涉及金额',
      dataIndex: 'amount',
      key: 'amount',
      width: 120,
      render: (amount: number | null) =>
        amount != null ? <span style={{ color: '#f5222d' }}>¥ {amount.toLocaleString()}</span> : <span style={{ color: '#999' }}>-</span>,
    },
    {
      title: '严重程度',
      dataIndex: 'severity',
      key: 'severity',
      width: 90,
      render: (severity: string | undefined) => {
        const s = severityMap[severity || '']
        if (!s) return <span style={{ color: '#999' }}>-</span>
        return <Tag color={s.color}>{s.text}</Tag>
      },
    },
    {
      title: '来源文档',
      dataIndex: 'source_doc',
      key: 'source_doc',
      width: 150,
      ellipsis: true,
      render: (text: string | undefined) => text || <span style={{ color: '#999' }}>-</span>,
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 90,
      render: (status: string) => {
        const s = statusMap[status] || { color: 'default', text: status }
        return <Tag color={s.color}>{s.text}</Tag>
      },
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 160,
      render: (text: string) => (text ? new Date(text).toLocaleString() : '-'),
    },
    {
      title: '操作',
      key: 'action',
      width: 240,
      render: (_: unknown, record: EvidenceItem) => renderActions(record),
    },
  ]

  if (loading && data.length === 0) {
    return <PageSkeleton layout="table" headerTitle="审计取证单管理" />
  }

  return (
    <div className={styles.container}>
      <PageHeader
        title="审计取证单管理"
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
            <Button
              type="primary"
              icon={<ExperimentOutlined />}
              onClick={() => setAiModalVisible(true)}
              disabled={!selectedProjectId}
            >
              AI生成取证单
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={handleCreate} disabled={!selectedProjectId}>
              新建取证单
            </Button>
          </Space>
        }
      />

      <div className={styles.section}>
        <Card>
          <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <Space>
              <Input
                placeholder="搜索问题描述或法规依据..."
                prefix={<SearchOutlined />}
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                style={{ width: 300 }}
                allowClear
              />
              <Select
                placeholder="状态筛选"
                allowClear
                style={{ width: 120 }}
                onChange={(value) => setStatusFilter(value)}
                options={[
                  { value: 'draft', label: '草稿' },
                  { value: 'pending', label: '待复核' },
                  { value: 'reviewed', label: '已复核' },
                  { value: 'confirmed', label: '已确认' },
                ]}
              />
            </Space>
          </div>
          <DataTable<EvidenceItem>
            columns={columns}
            data={filteredData}
            loading={loading}
            pagination={{
              pageSize: 10,
              showSizeChanger: true,
              showQuickJumper: true,
              total,
              showTotal: (t: number) => `共 ${t} 条`,
            }}
          />
        </Card>
      </div>

      {/* AI生成取证单弹窗 */}
      <Modal
        title="AI生成取证单"
        open={aiModalVisible}
        onOk={handleAIGenerate}
        onCancel={() => { if (!aiGenerating) setAiModalVisible(false) }}
        okText="开始生成"
        cancelText="取消"
        confirmLoading={aiGenerating}
        maskClosable={!aiGenerating}
        closable={!aiGenerating}
        width={480}
      >
        {aiGenerating ? (
          <div style={{ textAlign: 'center', padding: '32px 0' }}>
            <Spin size="large" />
            <div style={{ marginTop: 16, color: '#666', fontSize: 15 }}>AI正在分析项目资料...</div>
            <div style={{ marginTop: 8, color: '#999', fontSize: 13 }}>请耐心等待，生成完成后将自动刷新列表</div>
          </div>
        ) : (
          <div style={{ padding: '16px 0', fontSize: 15, color: '#333', lineHeight: 1.8 }}>
            系统将分析项目所有资料，自动识别基本情况与发现问题，生成取证单草稿。
          </div>
        )}
      </Modal>

      {/* 新建/编辑取证单弹窗 */}
      <Modal
        title={selectedItem ? '编辑取证单' : '新建取证单'}
        open={modalVisible}
        onOk={handleSubmit}
        onCancel={() => setModalVisible(false)}
        width={600}
        destroyOnHidden
      >
        <Form form={form} layout="vertical">
          <Form.Item label="基本情况" name="basic_situation">
            <TextArea rows={3} placeholder="请描述问题的基本情况（可选，AI生成时自动填充）" maxLength={2000} showCount />
          </Form.Item>
          <Form.Item label="问题描述" name="issue" rules={[{ required: true, message: '请输入问题描述', min: 2 }]}>
            <TextArea rows={4} placeholder="请描述审计发现的问题（至少2个字符）" maxLength={2000} showCount />
          </Form.Item>
          <Form.Item label="法规依据" name="regulation_basis">
            <TextArea rows={3} placeholder="请输入相关法规依据（可选）" maxLength={5000} />
          </Form.Item>
          <Form.Item label="涉及金额（元）" name="amount">
            <InputNumber
              style={{ width: '100%' }}
              placeholder="请输入涉及金额（可选）"
              min={0}
              formatter={value => `¥ ${value}`.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}
              parser={value => (value?.replace(/¥\s?|(,*)/g, '') ?? '') as unknown as 0}
            />
          </Form.Item>
        </Form>
      </Modal>

      {/* 取证单详情弹窗 */}
      <Modal
        title="取证单详情"
        open={detailVisible}
        onCancel={() => setDetailVisible(false)}
        footer={[
          <Button key="legal" type="primary" icon={<ExperimentOutlined />} onClick={() => selectedItem && handleGenerateLegal(selectedItem)}>
            生成法规定性
          </Button>,
          <Button key="close" onClick={() => setDetailVisible(false)}>关闭</Button>,
        ]}
        width={700}
      >
        {selectedItem && (
          <Descriptions bordered column={1}>
            <Descriptions.Item label="取证单ID">{selectedItem.id}</Descriptions.Item>
            <Descriptions.Item label="所属项目">{projectMap[selectedItem.project_id] || selectedItem.project_id}</Descriptions.Item>
            <Descriptions.Item label="基本情况" span={1}>
              <div style={{ whiteSpace: 'pre-wrap', maxHeight: 200, overflow: 'auto' }}>
                {selectedItem.basic_situation || '-'}
              </div>
            </Descriptions.Item>
            <Descriptions.Item label="问题描述">{selectedItem.issue}</Descriptions.Item>
            <Descriptions.Item label="法规依据">{selectedItem.regulation_basis || '-'}</Descriptions.Item>
            <Descriptions.Item label="涉及金额">
              {selectedItem.amount != null ? `¥ ${selectedItem.amount.toLocaleString()}` : '-'}
            </Descriptions.Item>
            <Descriptions.Item label="严重程度">
              {selectedItem.severity ? (
                <Tag color={severityMap[selectedItem.severity]?.color ?? 'default'}>
                  {severityMap[selectedItem.severity]?.text ?? selectedItem.severity}
                </Tag>
              ) : '-'}
            </Descriptions.Item>
            <Descriptions.Item label="来源文档">{selectedItem.source_doc || '-'}</Descriptions.Item>
            <Descriptions.Item label="状态">
              <Tag color={statusMap[selectedItem.status]?.color ?? 'default'}>
                {statusMap[selectedItem.status]?.text ?? selectedItem.status}
              </Tag>
            </Descriptions.Item>
            <Descriptions.Item label="创建时间">
              {selectedItem.created_at ? new Date(selectedItem.created_at).toLocaleString() : '-'}
            </Descriptions.Item>
          </Descriptions>
        )}
      </Modal>

      {/* 驳回弹窗 */}
      <Modal
        title="驳回取证单"
        open={rejectModalVisible}
        onOk={handleReject}
        onCancel={() => { setRejectModalVisible(false); setRejectingItem(null); setRejectReason('') }}
        okText="确认驳回"
        cancelText="取消"
        width={480}
      >
        <div style={{ marginBottom: 12 }}>请输入驳回原因（可选）：</div>
        <TextArea
          rows={3}
          value={rejectReason}
          onChange={(e) => setRejectReason(e.target.value)}
          placeholder="请说明驳回原因..."
          maxLength={500}
          showCount
        />
      </Modal>
    </div>
  )
}
