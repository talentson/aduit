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
import { useDocumentStore } from '../../../stores/documents'
import type { Document } from '../../../types'
import { PageHeader, DataTable, StatusTag, MetricCard, UploadCard, PageSkeleton } from '../../../components/common'
import type { DataTableColumn } from '../../../components/common/DataTable'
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
  const { setDocuments } = useDocumentStore()

  useEffect(() => {
    fetchDocuments()
  }, [])

  const fetchDocuments = async () => {
    setLoading(true)
    try {
      const response = await documentAPI.list()
      const result = response as any
      // 后端可能返回分页结构或数组
      const documentsArray = Array.isArray(result?.items) ? result.items
        : Array.isArray(result?.data) ? result.data
        : Array.isArray(result?.documents) ? result.documents
        : Array.isArray(result) ? result : []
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
    } catch (err) {
      console.error('[文档管理] 获取文档列表失败:', err)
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
    } catch (err: any) {
      // 表单验证错误不提示
      if (err?.errorFields) return
      console.error('[文档管理] 文书生成失败:', err)
      message.error(err?.message || '文书生成失败，请重试')
    }
  }

  const handlePreview = async (record: Document) => {
    try {
      const response = await documentAPI.preview(record.id) as any
      if (response) {
        setPreviewData(response.data || response)
        setPreviewModalVisible(true)
      } else {
        message.warning('该文档暂不支持预览')
      }
    } catch (err) {
      console.error('[文档管理] 预览失败:', err)
      message.error('预览失败')
    }
  }

  const handleDownload = async (record: Document) => {
    try {
      const blob = await documentAPI.download(record.id) as any
      // 创建下载链接
      if (blob instanceof Blob) {
        const url = window.URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = url
        a.download = record.name || record.filename || 'document'
        document.body.appendChild(a)
        a.click()
        document.body.removeChild(a)
        window.URL.revokeObjectURL(url)
      }
      message.success('下载开始')
    } catch (err) {
      console.error('[文档管理] 下载失败:', err)
      message.error('下载失败')
    }
  }

  const handleDelete = async (record: Document) => {
    Modal.confirm({
      title: '确认删除',
      content: `确定要删除文档"${record.name || record.filename}"吗？此操作不可撤销。`,
      okText: '删除',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        try {
          await documentAPI.delete(record.id)
          message.success('删除成功')
          fetchDocuments()
        } catch (err) {
          console.error('[文档管理] 删除失败:', err)
          message.error('删除失败')
        }
      },
    })
  }

  /**
   * 处理文件上传 — 使用 documentAPI.upload 并跟踪进度
   */
  const handleFileUpload = async (files: File[]) => {
    if (files.length === 0) return
    setUploading(true)
    setUploadProgress(0)

    let successCount = 0
    let failCount = 0

    for (let i = 0; i < files.length; i++) {
      const file = files[i]
      if (!file) continue
      const formData = new FormData()
      formData.append('file', file)

      try {
        await documentAPI.upload(formData, {
          onUploadProgress: (progressEvent) => {
            // 计算整体进度: 已完成文件 + 当前文件进度
            const fileProgress = progressEvent.total
              ? Math.round((progressEvent.loaded / progressEvent.total) * 100)
              : 0
            const overallProgress = Math.round(((i + fileProgress / 100) / files.length) * 100)
            setUploadProgress(overallProgress)
          },
        })
        successCount++
      } catch (err: any) {
        console.error(`[文档管理] 上传 ${file?.name ?? '未知文件'} 失败:`, err)
        failCount++
      }
    }

    setUploading(false)
    setUploadProgress(100)

    if (successCount > 0 && failCount === 0) {
      message.success(`全部 ${successCount} 个文件上传成功`)
    } else if (successCount > 0 && failCount > 0) {
      message.warning(`${successCount} 个文件上传成功，${failCount} 个文件上传失败`)
    } else {
      message.error('文件上传失败，请重试')
    }

    fetchDocuments()
  }

  const formatSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`
  }

  const columns: DataTableColumn<Document>[] = [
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
            onFilesReady={(files: File[]) => {
              // 使用新的上传方法，支持进度跟踪和错误处理
              handleFileUpload(files)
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

  if (loading && data.length === 0) {
    return <PageSkeleton layout="table" headerTitle="文档管理" />
  }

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
