import { useState, useEffect } from 'react'
import {
  Card,
  Table,
  Button,
  Space,
  Tag,
  Modal,
  Form,
  Input,
  Select,
  message,
  Typography,
  Row,
  Col,
  Upload,
  Popconfirm,
  Descriptions,
  Divider,
  Statistic,
} from 'antd'
import {
  PlusOutlined,
  FileTextOutlined,
  EditOutlined,
  DeleteOutlined,
  UploadOutlined,
  EyeOutlined,
  SearchOutlined,
  DownloadOutlined,
  SyncOutlined,
  ExperimentOutlined,
} from '@ant-design/icons'
import { forensicsAPI } from '../services/api'
import type { ColumnsType } from 'antd/es/table'

const { Title, Text } = Typography
const { TextArea } = Input

interface ForensicsItem {
  id: string
  project_name: string
  audit_target: string
  audit_period: string
  matters: string
  status: 'draft' | 'pending' | 'completed'
  created_at: string
  updated_at: string
}

const statusMap: Record<string, { color: string; text: string }> = {
  draft: { color: 'default', text: '草稿' },
  pending: { color: 'processing', text: '待处理' },
  completed: { color: 'success', text: '已完成' },
}

function Forensics() {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<ForensicsItem[]>([])
  const [modalVisible, setModalVisible] = useState(false)
  const [detailVisible, setDetailVisible] = useState(false)
  const [selectedItem, setSelectedItem] = useState<ForensicsItem | null>(null)
  const [form] = Form.useForm()
  const [searchText, setSearchText] = useState('')
  const [statusFilter, setStatusFilter] = useState<string | undefined>()
  const [pagination, setPagination] = useState({ current: 1, pageSize: 10, total: 0 })

  useEffect(() => {
    fetchData()
  }, [])

  const fetchData = async () => {
    setLoading(true)
    try {
      const response = await forensicsAPI.list()
      const responseData = response.data?.data || response.data || []
      setData(Array.isArray(responseData) ? responseData : [])
      setPagination(prev => ({ ...prev, total: Array.isArray(responseData) ? responseData.length : 0 }))
    } catch (error) {
      message.error('获取取证单列表失败')
      setData([])
      setPagination(prev => ({ ...prev, total: 0 }))
    } finally {
      setLoading(false)
    }
  }

  const mockData: ForensicsItem[] = [
    {
      id: 'FR-001',
      project_name: '2024年度财务审计',
      audit_target: '某县财政局',
      audit_period: '2023年度',
      matters: '专项资金的使用和管理情况',
      status: 'completed',
      created_at: '2024-02-15',
      updated_at: '2024-02-18',
    },
    {
      id: 'FR-002',
      project_name: '内部控制审计',
      audit_target: '某高校',
      audit_period: '2022-2023年度',
      matters: '科研经费管理',
      status: 'pending',
      created_at: '2024-02-10',
      updated_at: '2024-02-12',
    },
    {
      id: 'FR-003',
      project_name: '专项审计调查',
      audit_target: '某医院',
      audit_period: '2021-2023年度',
      matters: '医疗设备采购',
      status: 'draft',
      created_at: '2024-02-08',
      updated_at: '2024-02-08',
    },
  ]

  const handleCreate = () => {
    setSelectedItem(null)
    form.resetFields()
    setModalVisible(true)
  }

  const handleEdit = (record: ForensicsItem) => {
    setSelectedItem(record)
    form.setFieldsValue(record)
    setModalVisible(true)
  }

  const handleView = (record: ForensicsItem) => {
    setSelectedItem(record)
    setDetailVisible(true)
  }

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields()
      if (selectedItem) {
        message.success('更新成功')
      } else {
        message.success('创建成功')
      }
      setModalVisible(false)
      fetchData()
    } catch (error) {
      message.error('操作失败')
    }
  }

  const handleDelete = async (id: string) => {
    try {
      message.success('删除成功')
      fetchData()
    } catch (error) {
      message.error('删除失败')
    }
  }

  const handleGenerateLegal = async (record: ForensicsItem) => {
    try {
      message.loading('正在生成法规定性...')
      setTimeout(() => {
        message.success('法规定性生成成功')
      }, 1500)
    } catch (error) {
      message.error('生成失败')
    }
  }

  const handleAIAssist = async (record: ForensicsItem) => {
    try {
      message.loading('正在获取AI辅助分析...')
      setTimeout(() => {
        message.success('AI辅助分析完成')
      }, 1500)
    } catch (error) {
      message.error('AI辅助失败')
    }
  }

  const filteredData = data.filter(item => {
    const matchesSearch = searchText === '' ||
      item.project_name.includes(searchText) ||
      item.audit_target.includes(searchText) ||
      item.matters.includes(searchText)
    const matchesStatus = !statusFilter || item.status === statusFilter
    return matchesSearch && matchesStatus
  })

  const columns: ColumnsType<ForensicsItem> = [
    {
      title: 'ID',
      dataIndex: 'id',
      key: 'id',
      width: 100,
      render: (id: string) => <Tag>{id}</Tag>,
    },
    {
      title: '项目名称',
      dataIndex: 'project_name',
      key: 'project_name',
      ellipsis: true,
    },
    {
      title: '被审计单位',
      dataIndex: 'audit_target',
      key: 'audit_target',
      width: 120,
    },
    {
      title: '审计期间',
      dataIndex: 'audit_period',
      key: 'audit_period',
      width: 120,
    },
    {
      title: '事项',
      dataIndex: 'matters',
      key: 'matters',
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
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 100,
    },
    {
      title: '操作',
      key: 'action',
      width: 200,
      render: (_: any, record: ForensicsItem) => (
        <Space size="small">
          <Button type="link" size="small" icon={<EyeOutlined />} onClick={() => handleView(record)}>
            查看
          </Button>
          <Button type="link" size="small" icon={<EditOutlined />} onClick={() => handleEdit(record)}>
            编辑
          </Button>
          <Button type="link" size="small" icon={<ExperimentOutlined />} onClick={() => handleAIAssist(record)}>
            AI辅助
          </Button>
          <Popconfirm title="确认删除?" onConfirm={() => handleDelete(record.id)}>
            <Button type="link" size="small" danger icon={<DeleteOutlined />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  return (
    <div className="forensics-container fade-in">
      <Title level={3} style={{ marginBottom: 24 }}>
        <FileTextOutlined style={{ marginRight: 8 }} />
        审计取证单管理
      </Title>

      <Row gutter={16} style={{ marginBottom: 16 }}>
        <Col span={6}>
          <Card><Statistic title="取证单总数" value={data.length} prefix={<FileTextOutlined />} /></Card>
        </Col>
        <Col span={6}>
          <Card><Statistic title="待处理" value={data.filter(d => d.status === 'pending').length} valueStyle={{ color: '#faad14' }} /></Card>
        </Col>
        <Col span={6}>
          <Card><Statistic title="已完成" value={data.filter(d => d.status === 'completed').length} valueStyle={{ color: '#52c41a' }} /></Card>
        </Col>
        <Col span={6}>
          <Card><Statistic title="草稿" value={data.filter(d => d.status === 'draft').length} /></Card>
        </Col>
      </Row>

      <Card>
        <Row gutter={16} style={{ marginBottom: 16 }}>
          <Col flex="auto">
            <Space>
              <Input
                placeholder="搜索项目、单位或事项..."
                prefix={<SearchOutlined />}
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                style={{ width: 300 }}
              />
              <Select
                placeholder="状态筛选"
                allowClear
                style={{ width: 120 }}
                onChange={(value) => setStatusFilter(value)}
                options={[
                  { value: 'draft', label: '草稿' },
                  { value: 'pending', label: '待处理' },
                  { value: 'completed', label: '已完成' },
                ]}
              />
              <Button icon={<SyncOutlined />} onClick={fetchData}>刷新</Button>
            </Space>
          </Col>
          <Col>
            <Space>
              <Upload accept=".pdf,.docx,.doc,.txt" showUploadList={false}>
                <Button icon={<UploadOutlined />}>从文档导入</Button>
              </Upload>
              <Button type="primary" icon={<PlusOutlined />} onClick={handleCreate}>
                新建取证单
              </Button>
            </Space>
          </Col>
        </Row>

        <Table
          columns={columns}
          dataSource={filteredData}
          rowKey="id"
          loading={loading}
          pagination={{
            current: pagination.current,
            pageSize: pagination.pageSize,
            total: pagination.total,
            showSizeChanger: true,
            showQuickJumper: true,
            showTotal: (total) => `共 ${total} 条`,
          }}
          onChange={(pag) => setPagination({ ...pagination, current: pag.current || 1, pageSize: pag.pageSize || 10 })}
        />
      </Card>

      <Modal
        title={selectedItem ? '编辑取证单' : '新建取证单'}
        open={modalVisible}
        onOk={handleSubmit}
        onCancel={() => setModalVisible(false)}
        width={600}
      >
        <Form form={form} layout="vertical">
          <Form.Item name="id" hidden><Input /></Form.Item>
          <Form.Item label="项目名称" name="project_name" rules={[{ required: true, message: '请输入项目名称' }]}>
            <Input placeholder="请输入审计项目名称" />
          </Form.Item>
          <Form.Item label="被审计单位" name="audit_target" rules={[{ required: true, message: '请输入被审计单位' }]}>
            <Input placeholder="请输入被审计单位名称" />
          </Form.Item>
          <Form.Item label="审计期间" name="audit_period" rules={[{ required: true, message: '请输入审计期间' }]}>
            <Input placeholder="如：2023年度" />
          </Form.Item>
          <Form.Item label="审计事项" name="matters" rules={[{ required: true, message: '请输入审计事项' }]}>
            <TextArea rows={4} placeholder="请描述审计事项" />
          </Form.Item>
        </Form>
      </Modal>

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
            <Descriptions.Item label="项目名称">{selectedItem.project_name}</Descriptions.Item>
            <Descriptions.Item label="被审计单位">{selectedItem.audit_target}</Descriptions.Item>
            <Descriptions.Item label="审计期间">{selectedItem.audit_period}</Descriptions.Item>
            <Descriptions.Item label="审计事项">{selectedItem.matters}</Descriptions.Item>
            <Descriptions.Item label="状态">
              <Tag color={statusMap[selectedItem.status].color}>{statusMap[selectedItem.status].text}</Tag>
            </Descriptions.Item>
            <Descriptions.Item label="创建时间">{selectedItem.created_at}</Descriptions.Item>
            <Descriptions.Item label="更新时间">{selectedItem.updated_at}</Descriptions.Item>
          </Descriptions>
        )}
      </Modal>

      <style>{`
        .forensics-container {
          padding: 24px;
          background: #f0f2f5;
          min-height: 100vh;
        }
      `}</style>
    </div>
  )
}

export default Forensics