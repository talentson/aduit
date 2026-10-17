import { useState, useEffect } from 'react'
import {
  Card,
  Table,
  Button,
  Space,
  Tag,
  message,
  Modal,
  Form,
  Input,
  Select,
  Descriptions,
  Popconfirm,
} from 'antd'
import {
  PlusOutlined,
  EyeOutlined,
  DeleteOutlined,
  DownloadOutlined,
  ReloadOutlined,
} from '@ant-design/icons'
import { useTranslation } from 'react-i18next'
import { bidReviewAPI } from '../../../api'
import { PageHeader, StatusTag } from '../../../components/common'
import styles from './Reports.module.css'

function Reports() {
  const { t } = useTranslation()
  const [reports, setReports] = useState<any[]>([])
  const [loading, setLoading] = useState(false)
  const [modalOpen, setModalOpen] = useState(false)
  const [detailOpen, setDetailOpen] = useState(false)
  const [detailData, setDetailData] = useState<any>(null)
  const [form] = Form.useForm()

  const REPORT_TYPES = [
    { label: t('reports.typeCompliance'), value: 'compliance' },
    { label: t('reports.typeCollusion'), value: 'collusion' },
    { label: t('reports.typeFullReview'), value: 'full_review' },
    { label: t('reports.typeSummary'), value: 'summary' },
  ]

  useEffect(() => {
    fetchList()
  }, [])

  const fetchList = async () => {
    setLoading(true)
    try {
      const response = await bidReviewAPI.reports.list() as any
      setReports(response.items || response.data?.items || response.data || response || [])
    } catch {
      message.error(t('reports.loadFailed'))
    } finally {
      setLoading(false)
    }
  }

  const handleCreate = async (values: any) => {
    try {
      await bidReviewAPI.reports.create(values)
      message.success(t('reports.createSuccess'))
      setModalOpen(false)
      form.resetFields()
      fetchList()
    } catch {
      message.error(t('reports.createFailed'))
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await bidReviewAPI.reports.delete(id)
      message.success(t('reports.deleteSuccess'))
      fetchList()
    } catch {
      message.error(t('reports.deleteFailed'))
    }
  }

  const handleDownload = async (id: string) => {
    try {
      const response = await bidReviewAPI.reports.download(id) as any
      const url = window.URL.createObjectURL(new Blob([response.data]))
      const link = document.createElement('a')
      link.href = url
      link.setAttribute('download', `report_${id}.pdf`)
      document.body.appendChild(link)
      link.click()
      link.remove()
      window.URL.revokeObjectURL(url)
    } catch {
      message.error(t('reports.downloadFailed'))
    }
  }

  const handleView = async (id: string) => {
    try {
      const response = await bidReviewAPI.reports.getById(id) as any
      setDetailData(response.data?.data || response.data)
      setDetailOpen(true)
    } catch {
      message.error(t('reports.detailLoadFailed'))
    }
  }

  const columns = [
    {
      title: t('reports.reportName'),
      dataIndex: 'title',
      key: 'title',
      ellipsis: true,
    },
    {
      title: t('reports.projectName'),
      dataIndex: 'project_name',
      key: 'project_name',
      ellipsis: true,
    },
    {
      title: t('reports.reportType'),
      dataIndex: 'type',
      key: 'type',
      width: 120,
      render: (type: string) => {
        const typeMap: Record<string, string> = {
          compliance: t('reports.typeComplianceShort'),
          collusion: t('reports.typeCollusionShort'),
          full_review: t('reports.typeFullReviewShort'),
          summary: t('reports.typeSummaryShort'),
        }
        return <Tag>{typeMap[type] || type}</Tag>
      },
    },
    {
      title: t('reports.status'),
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => <StatusTag status={status} />,
    },
    {
      title: t('reports.createdAt'),
      dataIndex: 'created_at',
      key: 'created_at',
      width: 160,
    },
    {
      title: t('reports.action'),
      key: 'action',
      width: 200,
      render: (_: unknown, record: any) => (
        <Space>
          <Button size="small" icon={<EyeOutlined />} onClick={() => handleView(record.id)}>
            {t('reports.view')}
          </Button>
          {record.status === 'completed' && (
            <Button size="small" icon={<DownloadOutlined />} onClick={() => handleDownload(record.id)}>
              {t('reports.download')}
            </Button>
          )}
          <Popconfirm title={t('reports.confirmDelete')} onConfirm={() => handleDelete(record.id)}>
            <Button size="small" danger icon={<DeleteOutlined />}>
              {t('reports.delete')}
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  return (
    <div className={styles.container}>
      <PageHeader
        title={t('reports.title')}
        subtitle={t('reports.subtitle')}
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={fetchList} loading={loading}>
              {t('common.refresh')}
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
              {t('reports.createReport')}
            </Button>
          </Space>
        }
      />

      <Card>
        <Table
          columns={columns}
          dataSource={reports}
          rowKey="id"
          loading={loading}
          pagination={{ pageSize: 10, showSizeChanger: true, showTotal: (total: number) => t('reports.totalItems', { total }) }}
          scroll={{ x: 1000, y: 'calc(100vh - 380px)' }}
        />
      </Card>

      <Modal
        title={t('reports.createReport')}
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onOk={() => form.submit()}
        width={600}
      >
        <Form form={form} layout="vertical" onFinish={handleCreate}>
          <Form.Item name="title" label={t('reports.reportName')} rules={[{ required: true, message: t('reports.reportNameRequired') }]}>
            <Input placeholder={t('reports.reportNamePlaceholder')} />
          </Form.Item>
          <Form.Item name="project_name" label={t('reports.projectName')} rules={[{ required: true, message: t('reports.projectNameRequired') }]}>
            <Input placeholder={t('reports.projectNamePlaceholder')} />
          </Form.Item>
          <Form.Item name="project_id" label={t('reports.projectId')} rules={[{ required: true, message: t('reports.projectIdRequired') }]}>
            <Input placeholder={t('reports.projectIdPlaceholder')} />
          </Form.Item>
          <Form.Item name="type" label={t('reports.reportType')} rules={[{ required: true, message: t('reports.reportTypeRequired') }]}>
            <Select options={REPORT_TYPES} placeholder={t('reports.reportTypePlaceholder')} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={t('reports.reportDetail')}
        open={detailOpen}
        onCancel={() => setDetailOpen(false)}
        footer={null}
        width={700}
      >
        {detailData && (
          <Descriptions bordered column={1}>
            <Descriptions.Item label={t('reports.reportName')}>{detailData.title}</Descriptions.Item>
            <Descriptions.Item label={t('reports.projectName')}>{detailData.project_name}</Descriptions.Item>
            <Descriptions.Item label={t('reports.reportType')}>{detailData.type}</Descriptions.Item>
            <Descriptions.Item label={t('reports.status')}>
              <StatusTag status={detailData.status} />
            </Descriptions.Item>
            <Descriptions.Item label={t('reports.createdAt')}>{detailData.created_at}</Descriptions.Item>
            <Descriptions.Item label={t('reports.remarks')}>{detailData.remarks || '-'}</Descriptions.Item>
          </Descriptions>
        )}
      </Modal>
    </div>
  )
}

export default Reports
