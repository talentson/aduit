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
import { documentAPI, auditAPI } from '../../../api'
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

const FILE_TYPE_LABELS: Record<string, string> = {
  doc: 'Word文档',
  docx: 'Word文档',
  xls: 'Excel表格',
  xlsx: 'Excel表格',
  pdf: 'PDF文档',
  txt: '文本文档',
  png: '图片',
  jpg: '图片',
  jpeg: '图片',
  md: 'Markdown',
  csv: 'CSV文件',
}

const allowedFileTypes = ['.doc', '.docx', '.xls', '.xlsx', '.pdf', '.png', '.jpg', '.jpeg', '.txt']

export default function Documents() {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<Document[]>([])
  const [projectOptions, setProjectOptions] = useState<{ value: string; label: string }[]>([])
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
    fetchProjects()
  }, [])

  const fetchProjects = async () => {
    try {
      const response = await auditAPI.list({ page: 1, page_size: 100 }) as any
      const projects = response?.items || response?.data || response || []
      const list = Array.isArray(projects) ? projects : []
      setProjectOptions(
        list.map((p: any) => ({
          value: p.id,
          label: p.name || p.project_name || p.title || `项目-${p.id?.slice(0, 8) || ''}`,
        }))
      )
    } catch (err) {
      console.error('[文档管理] 获取项目列表失败:', err)
      setProjectOptions([])
    }
  }

  const fetchDocuments = async () => {
    setLoading(true)
    try {
      const response = await documentAPI.list()
      const result = response as any
      const documentsArray = Array.isArray(result?.items) ? result.items
        : Array.isArray(result?.data) ? result.data
        : Array.isArray(result?.documents) ? result.documents
        : Array.isArray(result) ? result : []
      setData(documentsArray)
      setDocuments(documentsArray)

      const total = documentsArray.length
      const thisMonth = documentsArray.filter((d: any) => {
        const docDate = new Date(d.created_at || d.uploaded_at)
        const now = new Date()
        return docDate.getMonth() === now.getMonth() && docDate.getFullYear() === now.getFullYear()
      }).length
      const pending = documentsArray.filter((d: any) => (d.status || 'approved') === 'draft').length
      const completed = documentsArray.filter((d: any) => (d.status || 'approved') === 'approved').length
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
      const result = await documentAPI.generateReport({
        template: values.template,
        project_id: values.project || '',
      }) as any
      const msg = result?.message || result?.data?.message || '文书生成成功'
      message.success(msg)
      setGenerateModalVisible(false)
      form.resetFields()
      fetchDocuments()
    } catch (err: any) {
      if (err?.errorFields) return
      console.error('[文档管理] 文书生成失败:', err)
      message.error(err?.response?.data?.message || err?.message || '文书生成失败，请重试')
    }
  }

  const [previewBlobUrl, setPreviewBlobUrl] = useState<string | null>(null)

  const handlePreview = async (record: Document) => {
    try {
      if (previewBlobUrl) {
        URL.revokeObjectURL(previewBlobUrl)
        setPreviewBlobUrl(null)
      }
      const response = await documentAPI.preview(record.id) as any
      const previewResult = response?.data || response
      if (previewResult) {
        if (previewResult.is_image || previewResult.is_pdf) {
          try {
            const blobUrl = await documentAPI.viewUrl(record.id)
            setPreviewBlobUrl(blobUrl)
            previewResult.preview_url = blobUrl
          } catch {
            message.warning('无法加载预览文件')
          }
        }
        setPreviewData(previewResult)
        setPreviewModalVisible(true)
      } else {
        message.warning('该文档暂不支持预览')
      }
    } catch (err) {
      console.error('[文档管理] 预览失败:', err)
      message.error('预览失败')
    }
  }

  const handleClosePreview = () => {
    if (previewBlobUrl) {
      URL.revokeObjectURL(previewBlobUrl)
      setPreviewBlobUrl(null)
    }
    setPreviewModalVisible(false)
  }

  const handleDownload = async (record: Document) => {
    try {
      const result = await documentAPI.download(record.id) as any
      const blob = result?.blob || result
      const serverFilename = result?.filename || ''
      if (blob instanceof Blob) {
        const url = window.URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = url
        a.download = serverFilename || record.name || record.filename || 'document'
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

  const formatSize = (bytes?: number | null) => {
    if (bytes == null || isNaN(bytes) || bytes < 0) return '0 B'
    if (bytes < 1024) return `${bytes} B`
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`
  }

  const getDocTypeLabel = (type?: string) => {
    if (!type) return '未知类型'
    const typeStr = String(type)
    const docType = documentTypes.find((t) => t.value === typeStr)
    if (docType) return docType.label
    return FILE_TYPE_LABELS[typeStr] || typeStr.toUpperCase()
  }

  const columns: DataTableColumn<Document>[] = [
    {
      title: '文档名称',
      dataIndex: 'name',
      key: 'name',
      ellipsis: true,
      render: (_: unknown, record: Document) => (
        <Space>
          <FileTextOutlined style={{ color: '#1E3A8A' }} />
          <strong>{record.name || record.filename}</strong>
        </Space>
      ),
    },
    {
      title: '类型',
      dataIndex: 'type',
      key: 'type',
      width: 120,
      render: (type: string) => <span>{getDocTypeLabel(type)}</span>,
    },
    {
      title: '大小',
      dataIndex: 'size',
      key: 'size',
      width: 100,
      render: (_: unknown, record: any) => formatSize(record.size || record.file_size || record.size_bytes),
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => <StatusTag status={status || 'approved'} />,
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 160,
      render: (_: unknown, record: any) => {
        const dateStr = record.created_at || record.uploaded_at
        return dateStr ? new Date(dateStr).toLocaleString() : '-'
      },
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
              支持格式: doc, docx, xls, xlsx, pdf, png, jpg, txt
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
              options={projectOptions}
              allowClear
              showSearch
              optionFilterProp="label"
            />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={previewData?.is_image ? '图片预览' : previewData?.is_pdf ? 'PDF预览' : '文档预览'}
        open={previewModalVisible}
        onCancel={handleClosePreview}
        footer={[
          <Button key="close" onClick={handleClosePreview}>
            关闭
          </Button>,
          <Button
            key="download"
            type="primary"
            icon={<DownloadOutlined />}
            onClick={() => {
              if (previewData) {
                handleDownload({
                  id: previewData.document_id || previewData.id,
                  name: previewData.filename || previewData.name,
                } as Document)
              }
            }}
          >
            下载
          </Button>,
        ]}
        width={previewData?.is_image ? 700 : previewData?.is_pdf ? 960 : 800}
        style={previewData?.is_pdf ? { top: 20 } : undefined}
      >
        {previewData && (
          <div>
            <p><strong>文件名:</strong> {previewData.name || previewData.filename}</p>
            <p><strong>文件类型:</strong> {previewData.file_type} ({previewData.extension?.toUpperCase()})</p>
            <p><strong>文件大小:</strong> {formatSize(previewData.file_size || previewData.size)}</p>
            <p><strong>创建时间:</strong> {previewData.created_at ? new Date(previewData.created_at).toLocaleString() : '-'}</p>

            {previewData.is_image && previewData.preview_url && (
              <div className={styles.previewImage}>
                <img
                  src={previewData.preview_url}
                  alt={previewData.name || previewData.filename}
                  style={{ maxWidth: '100%', maxHeight: '70vh', objectFit: 'contain' }}
                />
              </div>
            )}

            {previewData.is_pdf && previewData.preview_url && (
              <div className={styles.previewPdf}>
                <iframe
                  src={previewData.preview_url}
                  style={{ width: '100%', height: '75vh', border: '1px solid #d9d9d9', borderRadius: 4 }}
                  title={previewData.name || 'PDF预览'}
                />
              </div>
            )}

            {!previewData.is_image && !previewData.is_pdf && (previewData.content || previewData.text) && (
              <div className={styles.previewContent}>
                <pre className={styles.previewText}>
                  {previewData.content || previewData.text}
                </pre>
              </div>
            )}

            {!previewData.is_image && !previewData.is_pdf && !previewData.content && !previewData.text && (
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
