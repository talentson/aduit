import { useState, useEffect } from 'react'
import {
  Table,
  Button,
  Space,
  Tag,
  message,
  Modal,
  Form,
  Input,
  Descriptions,
  Steps,
  Tabs,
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
import styles from './FullReview.module.css'

function FullReview() {
  const [items, setItems] = useState<any[]>([])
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
      const response = await bidReviewAPI.fullReview.list() as any
      setItems(response.items || response.data?.items || response.data || response || [])
    } catch {
      message.error('加载完整审查列表失败')
    } finally {
      setLoading(false)
    }
  }

  const handleCreate = async (values: any) => {
    try {
      await bidReviewAPI.fullReview.create(values)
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
      await bidReviewAPI.fullReview.delete(id)
      message.success('删除成功')
      fetchList()
    } catch {
      message.error('删除失败')
    }
  }

  const handleView = async (id: string) => {
    try {
      const response = await bidReviewAPI.fullReview.getById(id) as any
      setDetailData(response.data?.data || response.data)
      setDetailOpen(true)
    } catch {
      message.error('加载详情失败')
    }
  }

  const handleRunReview = async (projectId: string) => {
    try {
      await bidReviewAPI.runFullReview({ project_id: projectId })
      message.success('完整审查已启动，请等待完成')
      fetchList()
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
      title: '审查阶段',
      key: 'phase',
      width: 200,
      render: (_: unknown, record: any) => (
        <Steps
          size="small"
          current={record.current_phase || 0}
          items={[
            { title: '符合性' },
            { title: '串标检测' },
            { title: '综合评分' },
            { title: '报告生成' },
          ]}
        />
      ),
    },
    {
      title: '审查进度',
      key: 'progress',
      width: 120,
      render: (_: unknown, record: any) => (
        <Progress percent={record.progress || 0} size="small" />
      ),
    },
    {
      title: '发现问题',
      key: 'issues',
      width: 100,
      render: (_: unknown, record: any) => (
        <Tag color={record.issue_count > 0 ? 'error' : 'success'}>
          {record.issue_count || 0}
        </Tag>
      ),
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
    },
    {
      title: '操作',
      key: 'action',
      width: 220,
      render: (_: unknown, record: any) => (
        <Space>
          {record.status === 'pending' && (
            <Button size="small" type="primary" icon={<PlayCircleOutlined />} onClick={() => handleRunReview(record.project_id)}>
              执行
            </Button>
          )}
          <Button size="small" icon={<EyeOutlined />} onClick={() => handleView(record.id)}>
            查看
          </Button>
          <Button size="small" danger icon={<DeleteOutlined />} onClick={() => handleDelete(record.id)}>
            删除
          </Button>
        </Space>
      ),
    },
  ]

  if (loading && items.length === 0) {
    return <PageSkeleton layout="table" headerTitle="完整审查" />
  }

  return (
    <div className={styles.container}>
      <PageHeader
        title="完整审查"
        subtitle="执行包含符合性审查和串标检测的完整审查流程"
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
            新建审查
          </Button>
        }
      />

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        rowKey="id"
      />

      <Modal
        title="新建完整审查"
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
        </Form>
      </Modal>

      <Modal
        title="审查详情"
        open={detailOpen}
        onCancel={() => setDetailOpen(false)}
        footer={null}
        width={800}
      >
        {detailData && (
          <>
            <Descriptions bordered column={2}>
              <Descriptions.Item label="项目名称">{detailData.project_name}</Descriptions.Item>
              <Descriptions.Item label="项目编号">{detailData.project_id}</Descriptions.Item>
              <Descriptions.Item label="状态">
                <StatusTag status={detailData.status} />
              </Descriptions.Item>
              <Descriptions.Item label="进度">{detailData.progress}%</Descriptions.Item>
            </Descriptions>

            {detailData.results && (
              <Tabs
                items={[
                  {
                    key: 'compliance',
                    label: '符合性审查',
                    children: detailData.results.compliance ? (
                      <Table
                        dataSource={detailData.results.compliance}
                        rowKey="id"
                        pagination={false}
                        columns={[
                          { title: '检查项', dataIndex: 'item', key: 'item' },
                          {
                            title: '结果',
                            dataIndex: 'result',
                            key: 'result',
                            width: 100,
                            render: (r: string) => <Tag color={r === 'pass' ? 'success' : 'error'}>{r === 'pass' ? '通过' : '不通过'}</Tag>,
                          },
                        ]}
                      />
                    ) : <Alert message="暂无数据" type="info" />,
                  },
                  {
                    key: 'collusion',
                    label: '串标检测',
                    children: detailData.results.collusion ? (
                      <Table
                        dataSource={detailData.results.collusion}
                        rowKey="id"
                        pagination={false}
                        columns={[
                          { title: '异常类型', dataIndex: 'type', key: 'type' },
                          { title: '详情', dataIndex: 'detail', key: 'detail', ellipsis: true },
                        ]}
                      />
                    ) : <Alert message="暂无数据" type="info" />,
                  },
                ]}
              />
            )}
          </>
        )}
      </Modal>
    </div>
  )
}

export default FullReview
