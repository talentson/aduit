import { useState, useEffect } from 'react'
import {
  Card,
  Button,
  Space,
  Modal,
  Form,
  Select,
  message,
  Typography,
  Row,
  Col,
  Tabs,
  Progress,
  TabsProps,
} from 'antd'
import {
  PlusOutlined,
  FileTextOutlined,
  DownloadOutlined,
  EyeOutlined,
  DeleteOutlined,
  SyncOutlined,
} from '@ant-design/icons'
import { documentAPI } from '../../../api'
import { useDocumentsStore } from '../../../stores/documents'
import type { Document } from '../../../types'
import { PageHeader, DataTable, StatusTag, MetricCard, UploadCard } from '../../../components/common'
import type { ColumnsType } from 'antd/es/table'
import styles from './Documents.module.css'

const { Text } = Typography

const documentTypes = [
  { value: 'audit_report', label: '审计报告' },
  { value: 'audit_summary', label: '审计摘要' },
  { value: 'audit_notice', label: '审计通知书' },
  { value: 'audit_decision', label: '审计决定书' },
  { value: 'audit_evidence', label: '审计取证单' },
  { value: 'audit_worksheet', label: '审计工作底稿' },
]

const allowedFileTypes = ['.doc', '.docx', '.xls', '.xlsx', '.pdf', '.png', '.jpg', '.jpeg', '.txt']

export default function Documents() {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<Document[]>([])
  const [stats, setStats] = useState({ total: 0, thisMonth: 0, pending: 0, completed: 0 })
  const [generateModalVisible, setGenerateModalVisible] = useState(false)
  const [previewModalVisible, setPreviewModalVisible] = useState(false)
  const [previewData, setPreviewData] = useState<any>(null)
  const [uploading, setUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [form] = Form.useForm()
  const { setDocuments } = useDocumentsStore()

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
      setDocuments(documentsArray)

      const total = documentsArray.length
      const thisMonth = documentsArray.filter((d: Document) => {
        const docDate = new Date(d.created_at)
        const now = new Date()
        return docDate.getMonth() === now.getMonth() && docDate.getFullYear() === now.getFullYear()
      }).length
      const pending = documentsArray.filter((d: Document) => d.status === 'draft').length
      const completed = documentsArray.filter((d: Document) => d.status === 'approved').length
      setStats({ total, thisMonth, pending, completed })
    } catch {
      message.error('获取文档列表失败')
      setData([])
    } finally {
      setLoading(false)
    }
  }

  const handleGenerate = async () => {
    try {
      const values = await form.validateFields()
      await documentAPI.generateReport({
        template: values.template,
        project_id: values.project || '',
      })
      message.success('文书生成成功')
      setGenerateModalVisible(false)
      form.resetFields()
      fetchDocuments()
    } catch {
      message.error('文书生成失败，请重试')
    }
  }

  const handlePreview = async (record: Document) => {
    try {
      const response = await documentAPI.preview(record.id)
      if (response.data) {
        setPreviewData(response.data)
        setPreviewModalVisible(true)
      } else {
        message.error('预览失败')
      }
    } catch {
      message.error('预览失败')
    }
  }

  const handleDownload = async (record: Document) => {
    try {
      await documentAPI.download(record.id)
      message.success('下载开始')
    } catch {
      message.error('下载失败')
    }
  }

  const handleDelete = async (record: Document) => {
    Modal.confirm({
      title: '确认删除',
      content: `确定要删除文档"${record.name}"吗？此操作不可撤销。`,
      okText: '删除',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        try {
          await documentAPI.delete(record.id)
          message.success('删除成功')
          fetchDocuments()
        } catch {
          message.error('删除失败')
        }
      },
    })
  }

  const formatSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`
  }

  const columns: ColumnsType<Document> = [
    {
      title: '文档名称',
      dataIndex: 'name',
      key: 'name',
      ellipsis: true,
      render: (text: string) => (
        <Space>
          <FileTextOutlined style={{ color: '#1E3A8A' }} />
          <strong>{text}</strong>
        </Space>
      ),
    },
    {
      title: '类型',
      dataIndex: 'type',
      key: 'type',
      width: 120,
      render: (type: string) => {
        const docType = documentTypes.find((t) => t.value === type)
        return <span>{docType?.label || type}</span>
      },
    },
    {
      title: '大小',
      dataIndex: 'size',
      key: 'size',
      width: 100,
      render: (size: number) => formatSize(size),
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => <StatusTag status={status} />,
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 160,
      render: (text: string) => new Date(text).toLocaleString(),
    },
    {
      title: '操作',
      key: 'action',
      width: 180,
      render: (_: unknown, record: Document) => (
        <Space>
          <Button type="link" size="small" icon={<EyeOutlined />} onClick={() => handlePreview(record)}>
            预览
          </Button>
          <Button type="link" size="small" icon={<DownloadOutlined />} onClick={() => handleDownload(record)}>
            下载
          </Button>
          <Button type="link" size="small" danger icon={<DeleteOutlined />} onClick={() => handleDelete(record)}>
            删除
          </Button>
        </Space>
      ),
    },
  ]

  const tabs: TabsProps['items'] = [
    {
      key: 'list',
      label: '文档列表',
      children: (
        <Card>
          <DataTable<Document>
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
      ),
    },
    {
      key: 'upload',
      label: '多格式导入',
      children: (
        <Card title="上传审计材料">
          <UploadCard
            maxSize={50}
            accept={allowedFileTypes.join(',')}
            onUploadStart={() => {
              setUploading(true)
              setUploadProgress(0)
            }}
            onUploadComplete={() => {
              setUploadProgress(100)
              message.success('上传完成')
              fetchDocuments()
            }}
            onUploadError={(error: Error) => {
              message.error(`上传失败: ${error.message}`)
            }}
            disabled={uploading}
          />

          {uploading && (
            <div className={styles.uploadProgress}>
              <Progress percent={uploadProgress} status="active" />
            </div>
          )}

          <div className={styles.uploadTips}>
            <Text type="secondary">
              支持格式: doc, docx, xls, xlsx, pdf, pdf-ocr, png, jpg, txt
              <br />
              单个文件大小不超过 50MB
            </Text>
          </div>
        </Card>
      ),
    },
  ]

  return (
    <div className={styles.container}>
      <PageHeader
        title="文档管理"
        extra={
          <Space>
            <Button icon={<SyncOutlined />} onClick={fetchDocuments}>
              刷新
            </Button>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => setGenerateModalVisible(true)}
            >
              生成文书
            </Button>
          </Space>
        }
      />

      <Row gutter={[16, 16]} className={styles.section}>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard title="文书总数" value={stats.total} prefix={<FileTextOutlined />} />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard title="本月生成" value={stats.thisMonth} prefix={<FileTextOutlined />} />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="待审核"
            value={stats.pending}
            valueStyle={{ color: '#faad14' }}
            suffix={`/ ${stats.total}`}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="已完成"
            value={stats.completed}
            valueStyle={{ color: '#52c41a' }}
            suffix={`/ ${stats.total}`}
          />
        </Col>
      </Row>

      <Tabs items={tabs} className={styles.section} defaultActiveKey="list" />

      <Modal
        title="生成审计文书"
        open={generateModalVisible}
        onOk={handleGenerate}
        onCancel={() => setGenerateModalVisible(false)}
        okText="生成"
        cancelText="取消"
      >
        <Form form={form} layout="vertical">
          <Form.Item
            name="template"
            label="文书类型"
            rules={[{ required: true, message: '请选择文书类型' }]}
          >
            <Select placeholder="选择文书类型" options={documentTypes} />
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
              <div className={styles.previewContent}>
                <pre className={styles.previewText}>
                  {previewData.content}
                </pre>
              </div>
            )}
            {!previewData.content && previewData.preview_url && (
              <div className={styles.previewFallback}>
                <Text type="secondary">该文件类型不支持在线预览，请下载后查看</Text>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  )
}
