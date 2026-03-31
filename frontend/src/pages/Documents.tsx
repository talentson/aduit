import { useState, useEffect } from 'react'
import {
  Card,
  Table,
  Button,
  Space,
  Tag,
  Modal,
  Form,
  Select,
  message,
  Typography,
  Row,
  Col,
  Upload,
  Progress,
  Statistic,
} from 'antd'
import {
  PlusOutlined,
  FileTextOutlined,
  DownloadOutlined,
  EyeOutlined,
  DeleteOutlined,
  UploadOutlined,
  SyncOutlined,
} from '@ant-design/icons'
import { documentAPI } from '../services/api'
import type { ColumnsType } from 'antd/es/table'

const { Title, Text } = Typography

interface Document {
  id: string
  name: string
  type: string
  size: number
  status: 'draft' | 'generated' | 'approved'
  created_at: string
}

const documentTypes = [
  { value: 'audit_report', label: '审计报告' },
  { value: 'audit_summary', label: '审计摘要' },
  { value: 'audit_notice', label: '审计通知书' },
  { value: 'audit_decision', label: '审计决定书' },
  { value: 'audit_evidence', label: '审计取证单' },
  { value: 'audit_worksheet', label: '审计工作底稿' },
]

function Documents() {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<Document[]>([])
  const [stats, setStats] = useState({ total: 0, thisMonth: 0, pending: 0, completed: 0 })
  const [modalVisible, setModalVisible] = useState(false)
  const [previewModalVisible, setPreviewModalVisible] = useState(false)
  const [previewData, setPreviewData] = useState<any>(null)
  const [form] = Form.useForm()
  const [uploading, setUploading] = useState(false)

  useEffect(() => {
    fetchDocuments()
  }, [])

  const fetchDocuments = async () => {
    setLoading(true)
    try {
      const response = await documentAPI.list()
      const documents = response.data?.data || response.data?.documents || response.data || []
      const documentsArray = Array.isArray(documents) ? documents : []
      setData(documentsArray)
      
      const total = documentsArray.length
      const thisMonth = documentsArray.filter((d: Document) => {
        const docDate = new Date(d.created_at)
        const now = new Date()
        return docDate.getMonth() === now.getMonth() && docDate.getFullYear() === now.getFullYear()
      }).length
      const pending = documentsArray.filter((d: Document) => d.status === 'draft').length
      const completed = documentsArray.filter((d: Document) => d.status === 'approved').length
      setStats({ total, thisMonth, pending, completed })
    } catch (error) {
      console.error('获取文档列表失败:', error)
      message.error('获取文档列表失败')
      setData([])
    } finally {
      setLoading(false)
    }
  }

  const handleGenerate = async () => {
    try {
      const values = await form.validateFields()
      message.success('文书生成中，请稍候...')
      setModalVisible(false)
    } catch (error) {
      message.error('请选择文书类型')
    }
  }

  const handlePreview = async (record: Document) => {
    try {
      const response = await documentAPI.preview(record.id)
      if (response.success) {
        setPreviewData(response.data)
        setPreviewModalVisible(true)
      } else {
        message.error('预览失败')
      }
    } catch (error) {
      console.error('预览文档失败:', error)
      message.error('预览失败')
    }
  }

  const handleDownload = async (record: Document) => {
    try {
      await documentAPI.download(record.id)
      message.success('下载开始')
    } catch (error) {
      console.error('下载文档失败:', error)
      message.error('下载失败')
    }
  }

  const handleDelete = async (record: Document) => {
    try {
      await documentAPI.delete(record.id)
      message.success('删除成功')
      fetchDocuments()
    } catch (error) {
      console.error('删除文档失败:', error)
      message.error('删除失败')
    }
  }

  const getTypeTag = (type: string) => {
    const docType = documentTypes.find((t) => t.value === type)
    return <Tag color="blue">{docType?.label || type}</Tag>
  }

  const getStatusTag = (status: string) => {
    switch (status) {
      case 'draft':
        return <Tag>草稿</Tag>
      case 'generated':
        return <Tag color="processing">已生成</Tag>
      case 'approved':
        return <Tag color="success">已审核</Tag>
      default:
        return <Tag>{status}</Tag>
    }
  }

  const formatSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`
  }

  const columns = [
    {
      title: '文档名称',
      dataIndex: 'name',
      key: 'name',
      render: (text: string) => (
        <Space>
          <FileTextOutlined style={{ color: '#1890ff' }} />
          <strong>{text}</strong>
        </Space>
      ),
    },
    {
      title: '类型',
      dataIndex: 'type',
      key: 'type',
      render: (type: string) => getTypeTag(type),
    },
    {
      title: '大小',
      dataIndex: 'size',
      key: 'size',
      render: (size: number) => formatSize(size),
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      render: (status: string) => getStatusTag(status),
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
    },
    {
      title: '操作',
      key: 'action',
      render: (_: any, record: Document) => (
        <Space>
          <Button type="link" icon={<EyeOutlined />} onClick={() => handlePreview(record)}>
            预览
          </Button>
          <Button type="link" icon={<DownloadOutlined />} onClick={() => handleDownload(record)}>
            下载
          </Button>
          <Button type="link" danger icon={<DeleteOutlined />} onClick={() => handleDelete(record)}>
            删除
          </Button>
        </Space>
      ),
    },
  ]

  return (
    <div className="fade-in">
      <Title level={3} style={{ marginBottom: 24 }}>审计文书</Title>

      <Row gutter={16} style={{ marginBottom: 24 }}>
        <Col span={6}>
          <Card><Statistic title="文书总数" value={stats.total} prefix={<FileTextOutlined />} /></Card>
        </Col>
        <Col span={6}>
          <Card><Statistic title="本月生成" value={stats.thisMonth} prefix={<FileTextOutlined />} /></Card>
        </Col>
        <Col span={6}>
          <Card><Statistic title="待审核" value={stats.pending} valueStyle={{ color: '#faad14' }} suffix={`/ ${stats.total}`} /></Card>
        </Col>
        <Col span={6}>
          <Card><Statistic title="已完成" value={stats.completed} valueStyle={{ color: '#52c41a' }} suffix={`/ ${stats.total}`} /></Card>
        </Col>
      </Row>

      <Card>
        <Row gutter={16} style={{ marginBottom: 16 }}>
          <Col flex="auto">
            <Space>
              <Button icon={<SyncOutlined />} onClick={fetchDocuments}>刷新</Button>
            </Space>
          </Col>
          <Col>
            <Space>
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={() => setModalVisible(true)}
              >
                生成文书
              </Button>
            </Space>
          </Col>
        </Row>

        <Table
          columns={columns}
          dataSource={data}
          rowKey="id"
          loading={loading}
          pagination={{ pageSize: 10 }}
        />
      </Card>

      <Modal
        title="生成审计文书"
        open={modalVisible}
        onOk={handleGenerate}
        onCancel={() => setModalVisible(false)}
      >
        <Form form={form} layout="vertical">
          <Form.Item
            name="template"
            label="文书类型"
            rules={[{ required: true, message: '请选择文书类型' }]}
          >
            <Select
              placeholder="选择文书类型"
              options={documentTypes}
            />
          </Form.Item>
          <Form.Item name="project" label="关联项目">
            <Select
              placeholder="选择审计项目"
              options={[
                { value: '1', label: '2024年度财务审计' },
                { value: '2', label: '内部控制专项审计' },
              ]}
            />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="文档预览"
        open={previewModalVisible}
        onCancel={() => setPreviewModalVisible(false)}
        footer={[
          <Button key="close" onClick={() => setPreviewModalVisible(false)}>
            关闭
          </Button>,
          <Button
            key="download"
            type="primary"
            icon={<DownloadOutlined />}
            onClick={() => {
              if (previewData) {
                handleDownload({ id: previewData.document_id } as Document)
              }
            }}
          >
            下载
          </Button>,
        ]}
        width={800}
      >
        {previewData && (
          <div>
            <p><strong>文件名:</strong> {previewData.name}</p>
            <p><strong>文件类型:</strong> {previewData.file_type}</p>
            <p><strong>文件大小:</strong> {formatSize(previewData.file_size)}</p>
            <p><strong>创建时间:</strong> {new Date(previewData.created_at).toLocaleString()}</p>
            {previewData.content && (
              <div style={{ marginTop: 16, padding: 16, background: '#f5f5f5', maxHeight: 400, overflow: 'auto' }}>
                <pre style={{ whiteSpace: 'pre-wrap', wordWrap: 'break-word' }}>
                  {previewData.content}
                </pre>
              </div>
            )}
            {!previewData.content && previewData.preview_url && (
              <div style={{ marginTop: 16, textAlign: 'center' }}>
                <Text type="secondary">该文件类型不支持在线预览,请下载后查看</Text>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  )
}

export default Documents
