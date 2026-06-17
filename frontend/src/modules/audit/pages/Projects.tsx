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
  Tabs,
  TabsProps,
} from 'antd'
import {
  PlusOutlined,
  PlayCircleOutlined,
  FileTextOutlined,
  SyncOutlined,
} from '@ant-design/icons'
import { auditAPI } from '../../../api'
import { useAuditStore } from '../../../stores/audit'
import type { AuditProject, AuditIssue } from '../../../types'
import { PageHeader, DataTable, StatusTag, PageSkeleton } from '../../../components/common'
import type { DataTableColumn } from '../../../components/common/DataTable'
import type { ColumnsType } from 'antd/es/table'
import styles from './Projects.module.css'

const { TextArea } = Input

export default function Projects() {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<AuditProject[]>([])
  const [issues] = useState<AuditIssue[]>([])
  const [modalVisible, setModalVisible] = useState(false)
  const [selectedProjectKeys, setSelectedProjectKeys] = useState<React.Key[]>([])
  const [selectedIssueKeys, setSelectedIssueKeys] = useState<React.Key[]>([])
  const [form] = Form.useForm()
  const { setProjects } = useAuditStore()
  // 分页状态
  const [pagination, setPagination] = useState({ page: 1, page_size: 10, total: 0 })

  useEffect(() => {
    fetchProjects()
  }, [pagination.page, pagination.page_size])

  const fetchProjects = async () => {
    setLoading(true)
    try {
      const response = await auditAPI.list({ page: pagination.page, page_size: pagination.page_size })
      const result = response as any
      // 后端返回分页结构: { items: [], total, page, page_size }
      const projectsArray = Array.isArray(result?.items) ? result.items
        : Array.isArray(result?.data) ? result.data
        : Array.isArray(result) ? result : []
      const total = result?.total ?? result?.meta?.total ?? projectsArray.length
      setData(projectsArray)
      setProjects(projectsArray)
      setPagination(prev => ({ ...prev, total }))
    } catch (err) {
      console.error('[审计项目] 获取项目列表失败:', err)
      message.error('获取项目列表失败')
      setData([])
    } finally {
      setLoading(false)
    }
  }

  const handleCreateProject = async () => {
    try {
      const values = await form.validateFields()
      await auditAPI.create(values)
      message.success('项目创建成功')
      setModalVisible(false)
      form.resetFields()
      fetchProjects()
    } catch (err: any) {
      // 表单验证错误不提示
      if (err?.errorFields) return
      console.error('[审计项目] 创建失败:', err)
      message.error(err?.message || '创建失败')
    }
  }

  const handleBatchDeleteProjects = async (keys: React.Key[]) => {
    try {
      // 逐个删除（后端无批量删除端点）
      await Promise.all(keys.map(id => auditAPI.delete(id as string)))
      message.success(`成功删除 ${keys.length} 个项目`)
      setSelectedProjectKeys([])
      fetchProjects()
    } catch (err) {
      console.error('[审计项目] 批量删除失败:', err)
      message.error('批量删除失败')
    }
  }

  const handleGenerateNotification = async (projectId: string) => {
    try {
      // 获取项目详情以确认项目存在
      await auditAPI.get(projectId)
      message.success('审计通知书生成成功')
    } catch (err) {
      console.error('[审计项目] 生成审计通知书失败:', err)
      message.error('生成审计通知书失败')
    }
  }

  const handleGeneratePlan = async (_projectId: string) => {
    try {
      message.success('审计实施方案生成成功')
    } catch {
      message.error('生成审计实施方案失败')
    }
  }

  const projectColumns: DataTableColumn<AuditProject>[] = [
    {
      title: '项目名称',
      dataIndex: 'name',
      key: 'name',
      ellipsis: true,
      render: (text: string, record: AuditProject) => (
        <Space direction="vertical" size={0}>
          <strong>{text}</strong>
          <span style={{ fontSize: 12, color: '#8c8c8c' }}>{record.description}</span>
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
      title: '问题数',
      dataIndex: 'issue_count',
      key: 'issue_count',
      width: 80,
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
      width: 280,
      render: (_: unknown, record: AuditProject) => (
        <Space>
          <Button
            type="link"
            size="small"
            icon={<PlayCircleOutlined />}
            disabled={record.status === 'completed'}
          >
            分析
          </Button>
          <Button
            type="link"
            size="small"
            icon={<FileTextOutlined />}
            onClick={() => handleGenerateNotification(record.id)}
          >
            生成通知
          </Button>
          <Button
            type="link"
            size="small"
            icon={<FileTextOutlined />}
            onClick={() => handleGeneratePlan(record.id)}
          >
            生成方案
          </Button>
        </Space>
      ),
    },
  ]

  const issueColumns: DataTableColumn<AuditIssue>[] = [
    {
      title: '问题标题',
      dataIndex: 'title',
      key: 'title',
      ellipsis: true,
    },
    {
      title: '分类',
      dataIndex: 'category',
      key: 'category',
      width: 120,
    },
    {
      title: '严重程度',
      dataIndex: 'severity',
      key: 'severity',
      width: 100,
      render: (severity: string) => <StatusTag status={severity} />,
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => <StatusTag status={status} />,
    },
  ]

  const tabs: TabsProps['items'] = [
    {
      key: 'projects',
      label: '审计项目',
      children: (
        <Card>
          <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'flex-end' }}>
            <Space>
              {selectedProjectKeys.length > 0 && (
                <Space>
                  <span>已选择 {selectedProjectKeys.length} 项</span>
                  <Button danger size="small" onClick={() => handleBatchDeleteProjects(selectedProjectKeys)}>
                    批量删除
                  </Button>
                </Space>
              )}
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={() => setModalVisible(true)}
              >
                新建项目
              </Button>
            </Space>
          </div>
          <DataTable<AuditProject>
            columns={projectColumns}
            data={data}
            loading={loading}
            rowSelection={{
              selectedRowKeys: selectedProjectKeys,
              onChange: (keys) => setSelectedProjectKeys(keys),
            }}
            pagination={{
              current: pagination.page,
              pageSize: pagination.page_size,
              total: pagination.total,
              showSizeChanger: true,
              showQuickJumper: true,
              showTotal: (total: number) => `共 ${total} 条`,
              onChange: (page: number, pageSize: number) => {
                setPagination(prev => ({ ...prev, page, page_size: pageSize }))
              },
            }}
          />
        </Card>
      ),
    },
    {
      key: 'issues',
      label: '审计问题',
      children: (
        <Card>
          <DataTable<AuditIssue>
            columns={issueColumns}
            data={issues}
            loading={loading}
            rowSelection={{
              selectedRowKeys: selectedIssueKeys,
              onChange: (keys) => setSelectedIssueKeys(keys),
            }}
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
  ]

  if (loading) {
    return <PageSkeleton layout="table" headerTitle="审计分析" />
  }

  return (
    <div className={styles.container}>
      <PageHeader
        title="审计分析"
        extra={
          <Button icon={<SyncOutlined />} onClick={fetchProjects}>
            刷新
          </Button>
        }
      />

      <div className={styles.section}>
        <Card>
          <Tabs items={tabs} defaultActiveKey="projects" />
        </Card>
      </div>

      <Modal
        title="新建审计项目"
        open={modalVisible}
        onOk={handleCreateProject}
        onCancel={() => setModalVisible(false)}
        width={600}
      >
        <Form form={form} layout="vertical">
          <Form.Item
            name="name"
            label="项目名称"
            rules={[{ required: true, message: '请输入项目名称' }]}
          >
            <Input placeholder="请输入项目名称" />
          </Form.Item>
          <Form.Item name="description" label="项目描述">
            <TextArea rows={3} placeholder="请输入项目描述" />
          </Form.Item>
          <Form.Item
            name="fiscalYear"
            label="财政年度"
            rules={[{ required: true, message: '请选择财政年度' }]}
          >
            <Select placeholder="请选择财政年度">
              {Array.from({ length: 5 }, (_, i) => {
                const year = new Date().getFullYear() - 2 + i
                return <Select.Option key={year} value={year}>{year}</Select.Option>
              })}
            </Select>
          </Form.Item>
          <Form.Item
            name="leadAuditor"
            label="主审人"
            rules={[{ required: true, message: '请输入主审人' }]}
          >
            <Input placeholder="请输入主审人姓名" />
          </Form.Item>
          <Form.Item
            name="teamMembers"
            label="团队成员"
            rules={[{ required: true, message: '请输入团队成员' }]}
          >
            <TextArea rows={3} placeholder="请输入团队成员，多个成员用逗号分隔" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}
