import { useState, useEffect } from 'react'
import {
  Card,
  Table,
  Button,
  Space,
  Tag,
  message,
  Progress,
  Descriptions,
} from 'antd'
import {
  ReloadOutlined,
  SyncOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  ClockCircleOutlined,
} from '@ant-design/icons'
import { auditAPI, projectSyncAPI } from '../../../api'
import { PageHeader } from '../../../components/common'
import type { ProjectSyncStatus, DataSourceStatus } from '../../../types'
import { formatDate } from '../../../utils/helpers'
import styles from './SyncStatus.module.css'

const SOURCE_STATUS_MAP: Record<string, { color: string; icon: React.ReactNode }> = {
  synced: { color: 'success', icon: <CheckCircleOutlined /> },
  syncing: { color: 'processing', icon: <SyncOutlined spin /> },
  failed: { color: 'error', icon: <CloseCircleOutlined /> },
  pending: { color: 'default', icon: <ClockCircleOutlined /> },
}

function SyncStatus() {
  const [projects, setProjects] = useState<ProjectSyncStatus[]>([])
  const [loading, setLoading] = useState(false)
  const [expandedKeys, setExpandedKeys] = useState<string[]>([])

  useEffect(() => {
    fetchProjects()
  }, [])

  const fetchProjects = async () => {
    setLoading(true)
    try {
      const response = await auditAPI.getProjects()
      const result = response as any
      const projectList = Array.isArray(result?.items) ? result.items
        : Array.isArray(result?.data) ? result.data
        : Array.isArray(result) ? result : []
      const syncStatuses: ProjectSyncStatus[] = await Promise.all(
        projectList.map(async (p: { id: string; name: string }) => {
          try {
            const syncRes = await projectSyncAPI.getProjectSyncStatus(p.id)
            const data = (syncRes as any)?.data || syncRes || {}
            return {
              project_id: p.id,
              project_name: p.name,
              data_sources: data.data_sources || [],
              overall_progress: data.overall_progress ?? data.sync_status === 'completed' ? 100 : 0,
              last_sync_at: data.last_sync_at || data.last_synced_at || data.synced_at,
            }
          } catch {
            return {
              project_id: p.id,
              project_name: p.name,
              data_sources: [],
              overall_progress: 0,
            }
          }
        })
      )
      setProjects(syncStatuses)
    } catch {
      message.error('加载项目列表失败')
    } finally {
      setLoading(false)
    }
  }

  const handleSync = async (projectId: string) => {
    try {
      await projectSyncAPI.syncProject(projectId)
      message.success('同步任务已启动')
      fetchProjects()
    } catch {
      message.error('启动同步失败')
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
      title: '总体进度',
      dataIndex: 'overall_progress',
      key: 'overall_progress',
      width: 200,
      render: (progress: number) => (
        <Progress
          percent={progress}
          size="small"
          status={progress === 100 ? 'success' : 'active'}
        />
      ),
    },
    {
      title: '数据源',
      key: 'sources',
      width: 150,
      render: (_: unknown, record: ProjectSyncStatus) => (
        <Space>
          {record.data_sources.map((s: DataSourceStatus) => {
            const statusInfo = SOURCE_STATUS_MAP[s.status] ?? SOURCE_STATUS_MAP.pending
            const color = statusInfo?.color ?? 'default'
            const icon = statusInfo?.icon ?? <ClockCircleOutlined />
            return (
              <Tag key={s.name} color={color} icon={icon}>
                {s.name}
              </Tag>
            )
          })}
        </Space>
      ),
    },
    {
      title: '最后同步',
      dataIndex: 'last_sync_at',
      key: 'last_sync_at',
      width: 160,
      render: (time: string) => formatDate(time, 'zh-CN', '从未同步'),
    },
    {
      title: '操作',
      key: 'action',
      width: 100,
      render: (_: unknown, record: ProjectSyncStatus) => (
        <Button
          size="small"
          type="primary"
          icon={<SyncOutlined />}
          onClick={() => handleSync(record.project_id)}
        >
          同步
        </Button>
      ),
    },
  ]

  return (
    <div className={styles.container}>
      <PageHeader
        title="项目同步状态"
        subtitle="查看各审计项目的数据同步进度和数据源状态"
        extra={
          <Button icon={<ReloadOutlined />} onClick={fetchProjects} loading={loading}>
            刷新
          </Button>
        }
      />

      <Card>
        <Table
          columns={columns}
          dataSource={projects}
          rowKey="project_id"
          loading={loading}
          pagination={{ pageSize: 10 }}
          expandable={{
            expandedRowKeys: expandedKeys,
            onExpand: (expanded, record) => {
              setExpandedKeys(
                expanded
                  ? [...expandedKeys, record.project_id]
                  : expandedKeys.filter((k) => k !== record.project_id)
              )
            },
            expandedRowRender: (record: ProjectSyncStatus) => (
              <div className={styles.expandContent}>
                <Descriptions title="数据源详情" bordered column={1} size="small">
                  {record.data_sources.map((source: DataSourceStatus) => {
                    const statusInfo = SOURCE_STATUS_MAP[source.status] ?? SOURCE_STATUS_MAP.pending
                    const color = statusInfo?.color ?? 'default'
                    const icon = statusInfo?.icon ?? <ClockCircleOutlined />
                    return (
                      <Descriptions.Item key={source.name} label={source.name}>
                        <Space direction="vertical">
                          <Tag color={color} icon={icon}>
                            {source.status}
                          </Tag>
                          <Space split={<span style={{ color: '#d9d9d9' }}>|</span>}>
                            <span>最后同步: {formatDate(source.last_sync_at, 'zh-CN', '从未同步')}</span>
                            {source.record_count != null && (
                              <span>
                                记录: {source.record_count}/{source.total_records}
                              </span>
                            )}
                          </Space>
                          {source.error_message && (
                            <Tag color="error">{source.error_message}</Tag>
                          )}
                        </Space>
                      </Descriptions.Item>
                    )
                  })}
                </Descriptions>
              </div>
            ),
          }}
        />
      </Card>
    </div>
  )
}

export default SyncStatus
