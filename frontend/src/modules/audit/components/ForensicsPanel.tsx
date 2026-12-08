import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Button,
  Card,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Space,
  Spin,
  Descriptions,
  Tag,
  message,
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
import { forensicsAPI } from '../../../api'
import { DataTable, PageSkeleton } from '../../../components/common'
import type { DataTableColumn } from '../../../components/common/DataTable'
import { parseError } from '../../../utils/errorHandler'
import type { EvidenceListStatus } from '../workbench/workbenchGuards'

const { TextArea } = Input

export interface EvidenceItem {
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

export interface ForensicsPanelProps {
  projectId: string
  projectName?: string
  onEvidenceState?: (status: EvidenceListStatus, count: number) => void
  onDirtyChange?: (dirty: boolean) => void
  showFilters?: boolean
  showSizeChanger?: boolean
}

export default function ForensicsPanel({
  projectId,
  projectName,
  onEvidenceState,
  onDirtyChange,
  showFilters = true,
  showSizeChanger = true,
}: ForensicsPanelProps) {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<EvidenceItem[]>([])
  const [total, setTotal] = useState(0)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [modalVisible, setModalVisible] = useState(false)
  const [detailVisible, setDetailVisible] = useState(false)
  const [selectedItem, setSelectedItem] = useState<EvidenceItem | null>(null)
  const [form] = Form.useForm()
  const [searchText, setSearchText] = useState('')
  const [statusFilter, setStatusFilter] = useState<string | undefined>()
  const [formError, setFormError] = useState<string | null>(null)

  const [aiModalVisible, setAiModalVisible] = useState(false)
  const [aiGenerating, setAiGenerating] = useState(false)

  const [rejectModalVisible, setRejectModalVisible] = useState(false)
  const [rejectingItem, setRejectingItem] = useState<EvidenceItem | null>(null)
  const [rejectReason, setRejectReason] = useState('')

  const onEvidenceStateRef = useRef(onEvidenceState)
  const onDirtyChangeRef = useRef(onDirtyChange)
  onEvidenceStateRef.current = onEvidenceState
  onDirtyChangeRef.current = onDirtyChange

  const fetchData = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const response = await forensicsAPI.list(projectId, {}) as {
        items?: EvidenceItem[]
        data?: { items?: EvidenceItem[] }
        total?: number
      } | EvidenceItem[]
      const result = (!Array.isArray(response) && response?.items)
        || (!Array.isArray(response) && response?.data?.items)
        || (Array.isArray(response) ? response : [])
      const list = Array.isArray(result) ? result : []
      const totalCount = (!Array.isArray(response) && response?.total != null)
        ? response.total
        : list.length
      setData(list)
      setTotal(totalCount)
      onEvidenceStateRef.current?.('ok', list.length)
    } catch (err: unknown) {
      setData([])
      setTotal(0)
      const reason = loadErrorMessage(err)
      setLoadError(reason)
      onEvidenceStateRef.current?.('error', 0)
    } finally {
      setLoading(false)
    }
  }, [projectId])

  useEffect(() => {
    void fetchData()
  }, [fetchData])

  const handleCreate = () => {
    setSelectedItem(null)
    setFormError(null)
    form.resetFields()
    setModalVisible(true)
    onDirtyChangeRef.current?.(true)
  }

  const handleView = (record: EvidenceItem) => {
    setSelectedItem(record)
    setDetailVisible(true)
  }

  const handleEdit = (record: EvidenceItem) => {
    if (record.status === 'confirmed') {
      handleView(record)
      return
    }
    setSelectedItem(record)
    setFormError(null)
    form.setFieldsValue({
      issue: record.issue,
      basic_situation: record.basic_situation,
      regulation_basis: record.regulation_basis,
      amount: record.amount,
    })
    setModalVisible(true)
    onDirtyChangeRef.current?.(true)
  }

  const closeForm = () => {
    setModalVisible(false)
    setFormError(null)
    form.resetFields()
    onDirtyChangeRef.current?.(false)
  }

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields()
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
        await forensicsAPI.create(projectId, payload, {})
        message.success('创建成功')
      }
      setModalVisible(false)
      setFormError(null)
      form.resetFields()
      onDirtyChangeRef.current?.(false)
      await fetchData()
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'errorFields' in err) return
      setFormError(loadErrorMessage(err))
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await forensicsAPI.delete(id)
      message.success('删除成功')
      await fetchData()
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

  const handleAIGenerate = async () => {
    setAiGenerating(true)
    try {
      await forensicsAPI.aiGenerate(projectId)
      message.success('AI取证单生成完成')
      setAiModalVisible(false)
      await fetchData()
    } catch (err: unknown) {
      message.error(loadErrorMessage(err) || 'AI生成失败')
    } finally {
      setAiGenerating(false)
    }
  }

  const handleReview = async (record: EvidenceItem) => {
    try {
      await forensicsAPI.review(record.id)
      message.success('已提交复核')
      await fetchData()
    } catch (err: unknown) {
      message.error(loadErrorMessage(err) || '提交复核失败')
    }
  }

  const handleConfirm = async (record: EvidenceItem) => {
    try {
      await forensicsAPI.confirm(record.id)
      message.success('复核通过')
      await fetchData()
    } catch (err: unknown) {
      message.error(loadErrorMessage(err) || '复核通过失败')
    }
  }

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
      await fetchData()
    } catch (err: unknown) {
      message.error(loadErrorMessage(err) || '驳回失败')
    }
  }

  const filteredData = data.filter((item) => {
    const matchesSearch = searchText === ''
      || (item.issue || '').includes(searchText)
      || (item.regulation_basis || '').includes(searchText)
    const matchesStatus = !statusFilter || item.status === statusFilter
    return matchesSearch && matchesStatus
  })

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
        <span>{projectName || record.project_id?.slice(0, 8)}</span>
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

  return (
    <div>
      <Space style={{ marginBottom: 16 }}>
        <Button icon={<SyncOutlined />} onClick={() => void fetchData()} disabled={!projectId}>
          刷新
        </Button>
        <Button
          type="primary"
          icon={<ExperimentOutlined />}
          onClick={() => setAiModalVisible(true)}
          disabled={!projectId}
        >
          AI生成取证单
        </Button>
        <Button type="primary" icon={<PlusOutlined />} onClick={handleCreate} disabled={!projectId}>
          新建取证单
        </Button>
      </Space>

      {loadError ? (
        <div>
          <div>{loadError}</div>
          <Button autoInsertSpace={false} onClick={() => void fetchData()}>重试</Button>
        </div>
      ) : loading && data.length === 0 ? (
        <PageSkeleton layout="table" headerTitle="审计取证单管理" />
      ) : (
        <Card>
          {showFilters ? (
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
          ) : null}
          <DataTable<EvidenceItem>
            columns={columns}
            data={filteredData}
            loading={loading}
            pagination={{
              pageSize: 10,
              showSizeChanger,
              showQuickJumper: true,
              total,
              showTotal: (t: number) => `共 ${t} 条`,
            }}
          />
        </Card>
      )}

      <Modal
        title="AI生成取证单"
        open={aiModalVisible}
        onOk={() => void handleAIGenerate()}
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

      <Modal
        title={selectedItem ? '编辑取证单' : '新建取证单'}
        open={modalVisible}
        onOk={() => void handleSubmit()}
        onCancel={closeForm}
        okText="确定"
        width={600}
        destroyOnHidden
      >
        <Form form={form} layout="vertical" preserve={false}>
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
        {formError ? <div>{formError}</div> : null}
      </Modal>

      <Modal
        title="取证单详情"
        open={detailVisible}
        onCancel={() => setDetailVisible(false)}
        footer={[
          <Button key="legal" type="primary" icon={<ExperimentOutlined />} onClick={() => selectedItem && void handleGenerateLegal(selectedItem)}>
            生成法规定性
          </Button>,
          <Button key="close" onClick={() => setDetailVisible(false)}>关闭</Button>,
        ]}
        width={700}
      >
        {selectedItem && (
          <Descriptions bordered column={1}>
            <Descriptions.Item label="取证单ID">{selectedItem.id}</Descriptions.Item>
            <Descriptions.Item label="所属项目">{projectName || selectedItem.project_id}</Descriptions.Item>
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

      <Modal
        title="驳回取证单"
        open={rejectModalVisible}
        onOk={() => void handleReject()}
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
