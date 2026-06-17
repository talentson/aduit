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
import { bidReviewAPI } from '../../../api'
import { PageHeader, StatusTag } from '../../../components/common'
import styles from './Reports.module.css'

const REPORT_TYPES = [
  { label: '符合性审查报告', value: 'compliance' },
  { label: '串标检测报告', value: 'collusion' },
  { label: '完整审查报告', value: 'full_review' },
  { label: '汇总报告', value: 'summary' },
]

function Reports() {
  const [reports, setReports] = useState<any[]>([])
  const [loading, setLoading] = useState(false)
  const [modalOpen, setModalOpen] = useState(false)
  const [detailOpen, setDetailOpen] = useState(false)
  const [detailData, setDetailData] = useState<any>(null)
  const [form] = Form.useForm()

  useEffect(() => {
    fetchList()
  }, [])

  const fetchList = async () => {
    setLoading(true)
    try {
      const response = await bidReviewAPI.reports.list() as any
      setReports(response.data?.data || response.data || [])
    } catch {
      message.error('加载报告列表失败')
    } finally {
      setLoading(false)
    }
  }

  const handleCreate = async (values: any) => {
    try {
      await bidReviewAPI.reports.create(values)
      message.success('创建成功')
      setModalOpen(false)
      form.resetFields()
      fetchList()
    } catch {
      message.error('创建失败')
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await bidReviewAPI.reports.delete(id)
      message.success('删除成功')
      fetchList()
    } catch {
      message.error('删除失败')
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
      message.error('下载失败')
    }
  }

  const handleView = async (id: string) => {
    try {
      const response = await bidReviewAPI.reports.getById(id) as any
      setDetailData(response.data?.data || response.data)
      setDetailOpen(true)
    } catch {
      message.error('加载报告详情失败')
    }
  }

  const columns = [
    {
      title: '报告名称',
      dataIndex: 'title',
      key: 'title',
      ellipsis: true,
    },
    {
      title: '项目',
      dataIndex: 'project_name',
      key: 'project_name',
      ellipsis: true,
    },
    {
      title: '类型',
      dataIndex: 'type',
      key: 'type',
      width: 120,
      render: (type: string) => {
        const typeMap: Record<string, string> = {
          compliance: '符合性',
          collusion: '串标检测',
          full_review: '完整审查',
          summary: '汇总',
        }
        return <Tag>{typeMap[type] || type}</Tag>
      },
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => <StatusTag status={status} />,
    },
    {
      title: '生成时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 160,
    },
    {
      title: '操作',
      key: 'action',
      width: 200,
      render: (_: unknown, record: any) => (
        <Space>
          <Button size="small" icon={<EyeOutlined />} onClick={() => handleView(record.id)}>
            查看
          </Button>
          {record.status === 'completed' && (
            <Button size="small" icon={<DownloadOutlined />} onClick={() => handleDownload(record.id)}>
              下载
            </Button>
          )}
          <Popconfirm title="确认删除？" onConfirm={() => handleDelete(record.id)}>
            <Button size="small" danger icon={<DeleteOutlined />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  return (
    <div className={styles.container}>
      <PageHeader
        title="报告管理"
        subtitle="管理和下载投标围标审查报告"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={fetchList} loading={loading}>
              刷新
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
              新建报告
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
          pagination={{ pageSize: 10, showSizeChanger: true, showTotal: (total: number) => `共 ${total} 条` }}
          scroll={{ x: 1000, y: 'calc(100vh - 380px)' }}
        />
      </Card>

      <Modal
        title="新建报告"
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onOk={() => form.submit()}
        width={600}
      >
        <Form form={form} layout="vertical" onFinish={handleCreate}>
          <Form.Item name="title" label="报告名称" rules={[{ required: true, message: '请输入报告名称' }]}>
            <Input placeholder="请输入报告名称" />
          </Form.Item>
          <Form.Item name="project_name" label="项目名称" rules={[{ required: true, message: '请输入项目名称' }]}>
            <Input placeholder="请输入项目名称" />
          </Form.Item>
          <Form.Item name="project_id" label="项目编号" rules={[{ required: true, message: '请输入项目编号' }]}>
            <Input placeholder="请输入项目编号" />
          </Form.Item>
          <Form.Item name="type" label="报告类型" rules={[{ required: true, message: '请选择报告类型' }]}>
            <Select options={REPORT_TYPES} placeholder="请选择报告类型" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="报告详情"
        open={detailOpen}
        onCancel={() => setDetailOpen(false)}
        footer={null}
        width={700}
      >
        {detailData && (
          <Descriptions bordered column={1}>
            <Descriptions.Item label="报告名称">{detailData.title}</Descriptions.Item>
            <Descriptions.Item label="项目名称">{detailData.project_name}</Descriptions.Item>
            <Descriptions.Item label="报告类型">{detailData.type}</Descriptions.Item>
            <Descriptions.Item label="状态">
              <StatusTag status={detailData.status} />
            </Descriptions.Item>
            <Descriptions.Item label="生成时间">{detailData.created_at}</Descriptions.Item>
            <Descriptions.Item label="备注">{detailData.remarks || '-'}</Descriptions.Item>
          </Descriptions>
        )}
      </Modal>
    </div>
  )
}

export default Reports
