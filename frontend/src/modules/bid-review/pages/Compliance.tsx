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
  Descriptions,
  Alert,
  Progress,
} from 'antd'
import {
  PlusOutlined,
  EyeOutlined,
  DeleteOutlined,
  PlayCircleOutlined,
} from '@ant-design/icons'
import { bidReviewAPI } from '../../../api'
import { PageHeader, DataTable, StatusTag, PageSkeleton } from '../../../components/common'
import styles from './Compliance.module.css'

const { TextArea } = Input

const RESULT_STATUS_MAP: Record<string, { color: string; text: string }> = {
  pass: { color: 'success', text: '通过' },
  fail: { color: 'error', text: '不通过' },
  warning: { color: 'warning', text: '警告' },
  pending: { color: 'default', text: '待审查' },
  processing: { color: 'processing', text: '审查中' },
}

function Compliance() {
  const [items, setItems] = useState<any[]>([])
  const [loading, setLoading] = useState(false)
  const [modalOpen, setModalOpen] = useState(false)
  const [detailOpen, setDetailOpen] = useState(false)
  const [detailData, setDetailData] = useState<any>(null)
  const [form] = Form.useForm()
  const [selectedProject, setSelectedProject] = useState<string | null>(null)
  const [results, setResults] = useState<any[]>([])

  useEffect(() => {
    fetchList()
  }, [])

  const fetchList = async () => {
    setLoading(true)
    try {
      const response = await bidReviewAPI.compliance.list() as any
      setItems(response.items || response.data?.items || response.data || response || [])
    } catch {
      message.error('加载符合性审查列表失败')
    } finally {
      setLoading(false)
    }
  }

  const handleCreate = async (values: any) => {
    try {
      await bidReviewAPI.compliance.create(values)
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
      await bidReviewAPI.compliance.delete(id)
      message.success('删除成功')
      fetchList()
    } catch {
      message.error('删除失败')
    }
  }

  const handleView = async (id: string) => {
    try {
      const response = await bidReviewAPI.compliance.getById(id) as any
      setDetailData(response.data?.data || response.data)
      setDetailOpen(true)
    } catch {
      message.error('加载详情失败')
    }
  }

  const handleRunCheck = async (projectId: string) => {
    try {
      await bidReviewAPI.compliance.runCheck(projectId)
      message.success('符合性审查已启动')
      const response = await bidReviewAPI.compliance.getResults(projectId) as any
      setResults(response.data?.data || response.data || [])
    } catch {
      message.error('启动审查失败')
    }
  }

  const columns = [
    {
      title: '项目名称',
      dataIndex: 'project_name',
      key: 'project_name',
      ellipsis: true,
    },
    {
      title: '投标人数量',
      dataIndex: 'bidder_count',
      key: 'bidder_count',
      width: 100,
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => <StatusTag status={status} />,
    },
    {
      title: '通过率',
      key: 'pass_rate',
      width: 120,
      render: (_: unknown, record: any) => (
        <Progress
          percent={record.pass_rate || 0}
          size="small"
          status={record.pass_rate >= 80 ? 'success' : record.pass_rate >= 60 ? 'normal' : 'exception'}
        />
      ),
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 160,
    },
    {
      title: '操作',
      key: 'action',
      width: 180,
      render: (_: unknown, record: any) => (
        <Space>
          <Button size="small" icon={<EyeOutlined />} onClick={() => handleView(record.id)}>
            查看
          </Button>
          <Button size="small" icon={<PlayCircleOutlined />} onClick={() => handleRunCheck(record.project_id)}>
            执行
          </Button>
          <Button size="small" danger icon={<DeleteOutlined />} onClick={() => handleDelete(record.id)}>
            删除
          </Button>
        </Space>
      ),
    },
  ]

  if (loading && items.length === 0) {
    return <PageSkeleton layout="table" headerTitle="符合性审查" />
  }

  return (
    <div className={styles.container}>
      <PageHeader
        title="符合性审查"
        subtitle="检查投标文件是否符合招标文件的基本要求"
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
            新建审查
          </Button>
        }
      />

      {selectedProject && (
        <Alert
          message={`正在查看项目 ${selectedProject} 的审查结果`}
          type="info"
          showIcon
          closable
          onClose={() => setSelectedProject(null)}
          className={styles.alert}
        />
      )}

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        rowKey="id"
      />

      <Modal
        title="新建符合性审查"
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onOk={() => form.submit()}
        width={600}
      >
        <Form form={form} layout="vertical" onFinish={handleCreate}>
          <Form.Item name="project_name" label="项目名称" rules={[{ required: true, message: '请输入项目名称' }]}>
            <Input placeholder="请输入项目名称" />
          </Form.Item>
          <Form.Item name="project_id" label="项目编号" rules={[{ required: true, message: '请输入项目编号' }]}>
            <Input placeholder="请输入项目编号" />
          </Form.Item>
          <Form.Item name="bidder_count" label="投标人数量" rules={[{ required: true, message: '请输入投标人数量' }]}>
            <Input type="number" min={1} />
          </Form.Item>
          <Form.Item name="description" label="审查说明">
            <TextArea rows={3} placeholder="请输入审查说明" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="审查详情"
        open={detailOpen}
        onCancel={() => setDetailOpen(false)}
        footer={null}
        width={700}
      >
        {detailData && (
          <Descriptions bordered column={1}>
            <Descriptions.Item label="项目名称">{detailData.project_name}</Descriptions.Item>
            <Descriptions.Item label="项目编号">{detailData.project_id}</Descriptions.Item>
            <Descriptions.Item label="投标人数量">{detailData.bidder_count}</Descriptions.Item>
            <Descriptions.Item label="状态">
              <StatusTag status={detailData.status} />
            </Descriptions.Item>
            <Descriptions.Item label="通过率">{detailData.pass_rate}%</Descriptions.Item>
            <Descriptions.Item label="审查说明">{detailData.description || '-'}</Descriptions.Item>
          </Descriptions>
        )}
      </Modal>

      {results.length > 0 && (
        <Card title="审查结果" className={styles.resultsCard}>
          <Table
            dataSource={results}
            rowKey="id"
            pagination={false}
            columns={[
              { title: '检查项', dataIndex: 'check_item', key: 'check_item' },
              {
                title: '结果',
                dataIndex: 'result',
                key: 'result',
                width: 100,
                render: (result: string) => {
                  const statusInfo = RESULT_STATUS_MAP[result] ?? RESULT_STATUS_MAP.pending
                  const color = statusInfo?.color ?? 'default'
                  const text = statusInfo?.text ?? result
                  return <Tag color={color}>{text}</Tag>
                },
              },
              { title: '详情', dataIndex: 'detail', key: 'detail', ellipsis: true },
            ]}
          />
        </Card>
      )}
    </div>
  )
}

export default Compliance
