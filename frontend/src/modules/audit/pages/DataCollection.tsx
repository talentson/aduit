import { useState, useEffect } from 'react'
import {
  Card,
  Button,
  Space,
  Modal,
  Form,
  Input,
  Select,
  message,
  Progress,
  Timeline,
  Alert,
} from 'antd'
import {
  PlusOutlined,
  UploadOutlined,
  SyncOutlined,
  LoadingOutlined,
} from '@ant-design/icons'
import { dataCollectionAPI } from '../../../api'
import type { ColumnsType } from 'antd/es/table'
import { PageHeader, DataTable, StatusTag, PageSkeleton } from '../../../components/common'
import type { DataTableColumn } from '../../../components/common/DataTable'
import styles from './DataCollection.module.css'

interface CollectionRecord {
  id: string
  audit_id: string
  project_name: string
  audit_target: string
  audit_period: string
  record_count: number
  status: 'collecting' | 'completed' | 'failed'
  created_at: string
  issues: string[]
}

export default function DataCollection() {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<CollectionRecord[]>([])
  const [modalVisible, setModalVisible] = useState(false)
  const [collecting, setCollecting] = useState(false)
  const [progress, setProgress] = useState(0)
  const [form] = Form.useForm()

  useEffect(() => {
    fetchData()
  }, [])

  const fetchData = async () => {
    setLoading(true)
    try {
      const response = await dataCollectionAPI.getStatistics()
      const records = (response as any)?.data || response || []
      setData(Array.isArray(records) ? records : [])
    } catch {
      message.error('获取数据失败')
      setData([])
    } finally {
      setLoading(false)
    }
  }

  const handleCreate = () => {
    form.resetFields()
    setModalVisible(true)
  }

  const handleCollect = async () => {
    try {
      const values = await form.validateFields()
      setCollecting(true)
      setProgress(0)

      const interval = setInterval(() => {
        setProgress((prev) => {
          if (prev >= 90) {
            clearInterval(interval)
            return 90
          }
          return prev + 10
        })
      }, 300)

      await dataCollectionAPI.collect({
        audit_id: values.project_name,
        project_name: values.project_name,
        audit_target: values.audit_target,
        audit_period: values.audit_period,
        issues: values.issues,
      })

      clearInterval(interval)
      setProgress(100)
      message.success('数据采集完成！')
      setTimeout(() => {
        setCollecting(false)
        setModalVisible(false)
        fetchData()
      }, 500)
    } catch {
      message.error('数据采集失败，请检查网络连接')
      setCollecting(false)
    }
  }

  const columns: DataTableColumn<CollectionRecord>[] = [
    {
      title: 'ID',
      dataIndex: 'id',
      key: 'id',
      width: 100,
      render: (id: string) => <span style={{ fontFamily: 'monospace' }}>{id}</span>,
    },
    {
      title: '审计项目',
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
      title: '采集数量',
      dataIndex: 'record_count',
      key: 'record_count',
      width: 100,
      render: (count: number) => count > 0 ? count.toLocaleString() : '-',
    },
    {
      title: '采集内容',
      dataIndex: 'issues',
      key: 'issues',
      width: 180,
      render: (issues: string[]) => (
        <Space wrap>
          {Array.isArray(issues) && issues.slice(0, 2).map((issue) => (
            <span key={issue} style={{ padding: '2px 8px', background: '#f0f0f0', borderRadius: 4, fontSize: 12 }}>{issue}</span>
          ))}
          {Array.isArray(issues) && issues.length > 2 && <span style={{ fontSize: 12 }}>+{issues.length - 2}</span>}
        </Space>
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
      render: (text: string) => new Date(text).toLocaleString(),
    },
  ]

  if (loading && data.length === 0) {
    return <PageSkeleton layout="table" headerTitle="数据采集管理" />
  }

  const collectingCount = data.filter((d) => d.status === 'collecting').length

  return (
    <div className={styles.container}>
      <PageHeader
        title="数据采集管理"
        extra={
          <Space>
            <Button icon={<SyncOutlined />} onClick={fetchData}>
              刷新
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={handleCreate}>
              新建采集任务
            </Button>
          </Space>
        }
      />

      {collectingCount > 0 && (
        <Alert
          message="数据采集中"
          description={`当前有 ${collectingCount} 个采集任务正在进行中，请稍候...`}
          type="info"
          showIcon
          icon={<LoadingOutlined />}
          style={{ marginBottom: 16 }}
        />
      )}

      <div className={styles.section}>
        <Card>
          <DataTable<CollectionRecord>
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
      </div>

      <Modal
        title="新建数据采集任务"
        open={modalVisible}
        onCancel={() => !collecting && setModalVisible(false)}
        footer={[
          <Button key="cancel" onClick={() => setModalVisible(false)} disabled={collecting}>
            取消
          </Button>,
          <Button
            key="collect"
            type="primary"
            icon={collecting ? <LoadingOutlined /> : <UploadOutlined />}
            onClick={handleCollect}
            loading={collecting}
          >
            {collecting ? '采集中...' : '开始采集'}
          </Button>,
        ]}
      >
        {collecting ? (
          <Space direction="vertical" style={{ width: '100%' }}>
            <div style={{ display: 'flex', justifyContent: 'center' }}>
              <Progress type="circle" percent={progress} />
            </div>
            <div style={{ textAlign: 'center' }}>
              <span>正在采集审计数据，请稍候...</span>
            </div>
            <Timeline
              items={[
                { color: 'green', children: '连接数据源' },
                { color: progress >= 30 ? 'green' : 'gray', children: '获取财务数据' },
                { color: progress >= 60 ? 'green' : 'gray', children: '获取银行流水' },
                { color: progress >= 90 ? 'green' : 'gray', children: '整理并存储' },
              ]}
            />
          </Space>
        ) : (
          <Form form={form} layout="vertical">
            <Form.Item label="审计项目" name="project_name" rules={[{ required: true, message: '请选择审计项目' }]}>
              <Select
                placeholder="选择审计项目"
                options={[
                  { value: 'AUD-001', label: '2024年度财务审计' },
                  { value: 'AUD-002', label: '内部控制审计' },
                  { value: 'AUD-003', label: '专项审计调查' },
                ]}
              />
            </Form.Item>

            <Form.Item label="被审计单位" name="audit_target" rules={[{ required: true, message: '请输入被审计单位' }]}>
              <Input placeholder="请输入被审计单位名称" />
            </Form.Item>

            <Form.Item label="审计期间" name="audit_period" rules={[{ required: true, message: '请输入审计期间' }]}>
              <Input placeholder="如：2023年度" />
            </Form.Item>

            <Form.Item label="采集内容" name="issues" rules={[{ required: true, message: '请选择采集内容' }]}>
              <Select
                mode="multiple"
                placeholder="选择需要采集的数据类型"
                options={[
                  { value: 'financial', label: '财务凭证' },
                  { value: 'bank', label: '银行对账单' },
                  { value: 'contract', label: '合同协议' },
                  { value: 'invoice', label: '发票票据' },
                  { value: 'meeting', label: '会议纪要' },
                  { value: 'internal', label: '内控制度' },
                  { value: 'approval', label: '审批流程' },
                ]}
              />
            </Form.Item>

            <Alert
              message="提示"
              description="数据采集过程可能需要几分钟时间，请耐心等待。采集过程中可以关闭此对话框，稍后刷新查看结果。"
              type="info"
              showIcon
              style={{ marginTop: 16 }}
            />
          </Form>
        )}
      </Modal>
    </div>
  )
}
