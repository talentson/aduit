import { useState, useEffect } from 'react'
import {
  Card,
  Table,
  Button,
  Space,
  Tag,
  message,
  Progress,
  Row,
  Col,
  Typography,
} from 'antd'
import {
  ReloadOutlined,
  PauseCircleOutlined,
  ImportOutlined,
  ExportOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  SyncOutlined,
  RedoOutlined,
} from '@ant-design/icons'
import { syncAPI } from '../../../api'
import { PageHeader, MetricCard, PageSkeleton } from '../../../components/common'
import type { SyncTask, SyncStats } from '../../../types'
import styles from './DataSync.module.css'

const { Text } = Typography

const STATUS_MAP: Record<string, { color: string; icon: React.ReactNode }> = {
  pending: { color: 'default', icon: <SyncOutlined /> },
  processing: { color: 'processing', icon: <SyncOutlined spin /> },
  completed: { color: 'success', icon: <CheckCircleOutlined /> },
  failed: { color: 'error', icon: <CloseCircleOutlined /> },
  cancelled: { color: 'default', icon: <PauseCircleOutlined /> },
}

function DataSync() {
  const [tasks, setTasks] = useState<SyncTask[]>([])
  const [stats, setStats] = useState<SyncStats>({
    total: 0,
    completed: 0,
    failed: 0,
    pending: 0,
    today_imports: 0,
    today_exports: 0,
    success_rate: 0,
    total_size: 0,
  })
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    fetchData()
  }, [])

  const fetchData = async () => {
    setLoading(true)
    try {
      const [importRes, exportRes, statsRes] = await Promise.allSettled([
        syncAPI.getImportTasks(),
        syncAPI.getExportTasks(),
        syncAPI.getStats(),
      ])

      const extractItems = (res: any) => {
        const data = res?.value || res
        return data?.items || data?.data?.items || data?.data || (Array.isArray(data) ? data : [])
      }

      const imports = extractItems(importRes).map((item: any) => ({ ...item, type: item.type || 'import' }))
      const exports = extractItems(exportRes).map((item: any) => ({ ...item, type: item.type || 'export' }))
      const allTasks = [...imports, ...exports].sort(
        (a: any, b: any) => new Date(b.created_at || 0).getTime() - new Date(a.created_at || 0).getTime()
      )
      setTasks(allTasks)

      const statsData = (statsRes.status === 'fulfilled' ? statsRes.value : null) as any
      setStats(statsData?.data || statsData || {
        total: allTasks.length,
        completed: allTasks.filter((t: any) => t.status === 'completed').length,
        failed: allTasks.filter((t: any) => t.status === 'failed').length,
        pending: allTasks.filter((t: any) => t.status === 'pending' || t.status === 'processing').length,
        today_imports: imports.length,
        today_exports: exports.length,
        success_rate: 0,
        total_size: 0,
      })
    } catch {
      message.error('加载同步数据失败')
    } finally {
      setLoading(false)
    }
  }

  const handleCancel = async (taskId: string) => {
    try {
      await syncAPI.cancelTask(taskId)
      message.success('已取消任务')
      fetchData()
    } catch {
      message.error('取消任务失败')
    }
  }

  const handleRetry = async (taskId: string) => {
    try {
      await syncAPI.retryTask(taskId)
      message.success('已重试任务')
      fetchData()
    } catch {
      message.error('重试任务失败')
    }
  }

  const columns = [
    {
      title: '类型',
      dataIndex: 'type',
      key: 'type',
      width: 80,
      render: (type: string) =>
        type === 'import' ? (
          <Tag icon={<ImportOutlined />} color="blue">导入</Tag>
        ) : (
          <Tag icon={<ExportOutlined />} color="green">导出</Tag>
        ),
    },
    {
      title: '文件名',
      dataIndex: 'file_name',
      key: 'file_name',
      ellipsis: true,
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 120,
      render: (status: string) => {
        const statusInfo = STATUS_MAP[status] ?? STATUS_MAP.pending
        const color = statusInfo?.color ?? 'default'
        const icon = statusInfo?.icon ?? <SyncOutlined />
        return (
          <Tag color={color} icon={icon}>
            {status}
          </Tag>
        )
      },
    },
    {
      title: '进度',
      dataIndex: 'progress',
      key: 'progress',
      width: 160,
      render: (progress: number, record: SyncTask) => (
        <Progress
          percent={progress}
          size="small"
          status={record.status === 'failed' ? 'exception' : record.status === 'completed' ? 'success' : 'active'}
        />
      ),
    },
    {
      title: '记录数',
      key: 'records',
      width: 120,
      render: (_: unknown, record: SyncTask) => (
        <Text>
          {record.processed_records ?? 0}/{record.total_records ?? 0}
        </Text>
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
      width: 120,
      render: (_: unknown, record: SyncTask) => (
        <Space>
          {record.status === 'processing' && (
            <Button size="small" danger onClick={() => handleCancel(record.id)}>
              取消
            </Button>
          )}
          {record.status === 'failed' && (
            <Button size="small" type="primary" icon={<RedoOutlined />} onClick={() => handleRetry(record.id)}>
              重试
            </Button>
          )}
        </Space>
      ),
    },
  ]

  if (loading && tasks.length === 0) {
    return <PageSkeleton layout="table" headerTitle="数据同步中心" />
  }

  return (
    <div className={styles.container}>
      <PageHeader
        title="数据同步中心"
        subtitle="监控导入/导出任务状态，管理同步任务"
        extra={
          <Button icon={<ReloadOutlined />} onClick={fetchData} loading={loading}>
            刷新
          </Button>
        }
      />

      <Row gutter={16} className={styles.statsRow}>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="今日导入"
            value={stats.today_imports}
            prefix={<ImportOutlined />}
            valueStyle={{ color: '#1890ff' }}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="今日导出"
            value={stats.today_exports}
            prefix={<ExportOutlined />}
            valueStyle={{ color: '#52c41a' }}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="成功率"
            value={`${stats.success_rate}%`}
            prefix={<CheckCircleOutlined />}
            valueStyle={{ color: stats.success_rate >= 90 ? '#52c41a' : '#faad14' }}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="总数据量"
            value={`${((stats.total_size ?? 0) / 1024 / 1024).toFixed(1)} MB`}
            prefix={<SyncOutlined />}
          />
        </Col>
      </Row>

      <Card>
        <Table
          columns={columns}
          dataSource={tasks}
          rowKey="id"
          loading={loading}
          pagination={{ pageSize: 10, showSizeChanger: true, showTotal: (total: number) => `共 ${total} 条` }}
          scroll={{ x: 1200, y: 'calc(100vh - 440px)' }}
        />
      </Card>
    </div>
  )
}

export default DataSync
