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
  Alert,
  Row,
  Col,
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
import styles from './Collusion.module.css'

const COLLUSION_TYPES: Record<string, { color: string; text: string }> = {
  high_similarity: { color: 'error', text: '高度相似' },
  same_ip: { color: 'error', text: '同IP投标' },
  same_device: { color: 'error', text: '同设备投标' },
  price_pattern: { color: 'warning', text: '价格异常' },
  document_similarity: { color: 'warning', text: '文档相似' },
  contact_info: { color: 'warning', text: '联系方式相同' },
}

function Collusion() {
  const [items, setItems] = useState<any[]>([])
  const [loading, setLoading] = useState(false)
  const [modalOpen, setModalOpen] = useState(false)
  const [form] = Form.useForm()
  const [matrixOpen, setMatrixOpen] = useState(false)
  const [matrixData, setMatrixData] = useState<any[]>([])

  useEffect(() => {
    fetchList()
  }, [])

  const fetchList = async () => {
    setLoading(true)
    try {
      const response = await bidReviewAPI.collusion.list() as any
      setItems(response.data?.data || response.data || [])
    } catch {
      message.error('加载串标检测列表失败')
    } finally {
      setLoading(false)
    }
  }

  const handleCreate = async (values: any) => {
    try {
      await bidReviewAPI.collusion.create(values)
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
      await bidReviewAPI.collusion.delete(id)
      message.success('删除成功')
      fetchList()
    } catch {
      message.error('删除失败')
    }
  }

  const handleRunDetection = async (projectId: string) => {
    try {
      await bidReviewAPI.collusion.runDetection(projectId)
      message.success('串标检测已启动')
      const [resultsRes, matrixRes] = await Promise.all([
        bidReviewAPI.collusion.getResults(projectId),
        bidReviewAPI.collusion.getSimilarityMatrix(projectId),
      ]) as any
      setItems(resultsRes.data?.data || resultsRes.data || [])
      setMatrixData(matrixRes.data?.data || matrixRes.data || [])
    } catch {
      message.error('启动检测失败')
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
      title: '异常数量',
      key: 'anomaly_count',
      width: 100,
      render: (_: unknown, record: any) => (
        <Tag color={record.anomaly_count > 0 ? 'error' : 'success'}>
          {record.anomaly_count || 0}
        </Tag>
      ),
    },
    {
      title: '相似度',
      dataIndex: 'similarity_score',
      key: 'similarity_score',
      width: 120,
      render: (score: number) => (
        <Progress
          percent={score || 0}
          size="small"
          status={score >= 80 ? 'exception' : score >= 60 ? 'normal' : 'success'}
        />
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
          <Button size="small" icon={<PlayCircleOutlined />} onClick={() => handleRunDetection(record.project_id)}>
            检测
          </Button>
          <Button size="small" icon={<EyeOutlined />} onClick={() => setMatrixOpen(true)}>
            相似度
          </Button>
          <Button size="small" danger icon={<DeleteOutlined />} onClick={() => handleDelete(record.id)}>
            删除
          </Button>
        </Space>
      ),
    },
  ]

  if (loading && items.length === 0) {
    return <PageSkeleton layout="table" headerTitle="串标检测" />
  }

  return (
    <div className={styles.container}>
      <PageHeader
        title="串标检测"
        subtitle="检测投标人之间的异常关联和串标行为"
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
            新建检测
          </Button>
        }
      />

      <Row gutter={16} className={styles.statsRow ?? ''}>
        <Col span={6}>
          <Card className={styles.statCard ?? ''}>
            <div className={styles.statValue ?? ''}>{items.reduce((sum, i) => sum + (i.anomaly_count || 0), 0)}</div>
            <div className={styles.statLabel ?? ''}>异常总数</div>
          </Card>
        </Col>
        <Col span={6}>
          <Card className={styles.statCard ?? ''}>
            <div className={styles.statValue ?? ''}>{items.filter(i => i.anomaly_count > 0).length}</div>
            <div className={styles.statLabel ?? ''}>异常项目</div>
          </Card>
        </Col>
        <Col span={6}>
          <Card className={styles.statCard ?? ''}>
            <div className={styles.statValue ?? ''}>
              {items.length > 0 ? Math.round(items.reduce((sum, i) => sum + (i.similarity_score || 0), 0) / items.length) : 0}%
            </div>
            <div className={styles.statLabel}>平均相似度</div>
          </Card>
        </Col>
        <Col span={6}>
          <Card className={styles.statCard}>
            <div className={styles.statValue}>{items.length}</div>
            <div className={styles.statLabel}>检测总数</div>
          </Card>
        </Col>
      </Row>

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        rowKey="id"
      />

      <Modal
        title="新建串标检测"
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
            <Input type="number" min={2} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="相似度矩阵"
        open={matrixOpen}
        onCancel={() => setMatrixOpen(false)}
        footer={null}
        width={800}
      >
        {matrixData.length > 0 ? (
          <Table
            dataSource={matrixData}
            rowKey="id"
            pagination={false}
            columns={[
              { title: '投标人A', dataIndex: 'bidder_a', key: 'bidder_a' },
              { title: '投标人B', dataIndex: 'bidder_b', key: 'bidder_b' },
              {
                title: '相似度',
                dataIndex: 'similarity',
                key: 'similarity',
                width: 150,
                render: (sim: number) => (
                  <Tag color={sim >= 80 ? 'error' : sim >= 60 ? 'warning' : 'success'}>
                    {sim}%
                  </Tag>
                ),
              },
              {
                title: '异常类型',
                dataIndex: 'type',
                key: 'type',
                width: 150,
                render: (type: string) => {
                  const typeInfo = COLLUSION_TYPES[type] ?? { color: 'default', text: type }
                  const { color, text } = typeInfo
                  return <Tag color={color}>{text}</Tag>
                },
              },
            ]}
          />
        ) : (
          <Alert message="暂无相似度数据" type="info" showIcon />
        )}
      </Modal>
    </div>
  )
}

export default Collusion
