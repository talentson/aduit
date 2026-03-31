import { useState, useEffect } from 'react'
import {
  Card,
  Table,
  Button,
  Space,
  Tag,
  Modal,
  Form,
  Input,
  Select,
  message,
  Typography,
  Row,
  Col,
  Progress,
  Upload,
  Tabs,
  Statistic,
} from 'antd'
import {
  PlusOutlined,
  PlayCircleOutlined,
  FileTextOutlined,
  WarningOutlined,
  CheckCircleOutlined,
} from '@ant-design/icons'
import { auditAPI } from '../services/api'
import BatchOperations from '../components/BatchOperations'

const { Title, Text } = Typography
const { TextArea } = Input

interface AuditProject {
  id: string
  name: string
  description: string
  status: 'pending' | 'analyzing' | 'completed'
  issue_count: number
  created_at: string
}

interface AuditIssue {
  id: string
  title: string
  description: string
  category: string
  severity: 'low' | 'medium' | 'high' | 'critical'
  status: 'pending' | 'confirmed' | 'resolved'
}

function Audit() {
  const [loading, setLoading] = useState(false)
  const [projects, setProjects] = useState<AuditProject[]>([])
  const [issues, setIssues] = useState<AuditIssue[]>([])
  const [modalVisible, setModalVisible] = useState(false)
  const [activeTab, setActiveTab] = useState('projects')
  const [selectedProjectKeys, setSelectedProjectKeys] = useState<string[]>([])
  const [selectedIssueKeys, setSelectedIssueKeys] = useState<string[]>([])
  const [form] = Form.useForm()

  useEffect(() => {
    fetchProjects()
  }, [])

  const fetchProjects = async () => {
    setLoading(true)
    try {
      const response = await auditAPI.getProjects()
      if (response.data?.success) {
        const projects = response.data?.data || []
        setProjects(Array.isArray(projects) ? projects : [])
      } else {
        message.error('获取项目列表失败')
        setProjects([])
      }
    } catch (error) {
      console.error('获取项目列表失败:', error)
      message.error('获取项目列表失败')
      setProjects([])
    } finally {
      setLoading(false)
    }
  }

  const handleCreateProject = async () => {
    try {
      const values = await form.validateFields()
      await auditAPI.createProject(values)
      message.success('项目创建成功')
      setModalVisible(false)
      fetchProjects()
    } catch (error) {
      message.error('创建失败')
    }
  }

  const handleBatchDeleteProjects = (keys: string[]) => {
    message.success(`删除了 ${keys.length} 个项目`)
    setSelectedProjectKeys([])
  }

  const handleBatchUpdateProjects = (keys: string[], status: string) => {
    message.success(`更新了 ${keys.length} 个项目的状态为 ${status}`)
    setSelectedProjectKeys([])
  }

  const handleBatchDeleteIssues = (keys: string[]) => {
    message.success(`删除了 ${keys.length} 个问题`)
    setSelectedIssueKeys([])
  }

  const handleBatchUpdateIssues = (keys: string[], status: string) => {
    message.success(`更新了 ${keys.length} 个问题的状态为 ${status}`)
    setSelectedIssueKeys([])
  }

  const handleGenerateNotification = async (projectId: string) => {
    try {
      const response = await auditAPI.generateNotification(projectId)
      if (response.data?.success) {
        const { filename, content } = response.data.data
        // 创建下载链接
        const link = document.createElement('a')
        const blob = new Blob([atob(content)], { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' })
        link.href = URL.createObjectURL(blob)
        link.download = filename
        document.body.appendChild(link)
        link.click()
        document.body.removeChild(link)
        message.success('审计通知书生成成功')
      } else {
        message.error('生成审计通知书失败')
      }
    } catch (error) {
      console.error('生成审计通知书失败:', error)
      message.error('生成审计通知书失败')
    }
  }

  const handleGeneratePlan = async (projectId: string) => {
    try {
      const response = await auditAPI.generatePlan(projectId)
      if (response.data?.success) {
        const { filename, content } = response.data.data
        // 创建下载链接
        const link = document.createElement('a')
        const blob = new Blob([atob(content)], { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' })
        link.href = URL.createObjectURL(blob)
        link.download = filename
        document.body.appendChild(link)
        link.click()
        document.body.removeChild(link)
        message.success('审计实施方案生成成功')
      } else {
        message.error('生成审计实施方案失败')
      }
    } catch (error) {
      console.error('生成审计实施方案失败:', error)
      message.error('生成审计实施方案失败')
    }
  }

  const getStatusTag = (status: string) => {
    switch (status) {
      case 'pending':
        return <Tag color="default">待开始</Tag>
      case 'analyzing':
        return <Tag color="processing">分析中</Tag>
      case 'completed':
        return <Tag color="success">已完成</Tag>
      default:
        return <Tag>{status}</Tag>
    }
  }

  const getSeverityTag = (severity: string) => {
    switch (severity) {
      case 'critical':
        return <Tag color="red">严重</Tag>
      case 'high':
        return <Tag color="orange">高</Tag>
      case 'medium':
        return <Tag color="blue">中</Tag>
      case 'low':
        return <Tag>低</Tag>
      default:
        return <Tag>{severity}</Tag>
    }
  }

  const projectColumns = [
    {
      title: '项目名称',
      dataIndex: 'name',
      key: 'name',
      render: (text: string, record: AuditProject) => (
        <Space direction="vertical" size={0}>
          <strong>{text}</strong>
          <Text type="secondary" style={{ fontSize: 12 }}>{record.description}</Text>
        </Space>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      render: (status: string) => getStatusTag(status),
    },
    {
      title: '问题数',
      dataIndex: 'issue_count',
      key: 'issue_count',
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
    },
    {
      title: '操作',
      key: 'action',
      render: (_: any, record: AuditProject) => (
        <Space>
          <Button
            type="link"
            icon={<PlayCircleOutlined />}
            disabled={record.status === 'completed'}
          >
            分析
          </Button>
          <Button 
            type="link" 
            icon={<FileTextOutlined />}
            onClick={() => handleGenerateNotification(record.id)}
          >
            生成通知
          </Button>
          <Button 
            type="link" 
            icon={<FileTextOutlined />}
            onClick={() => handleGeneratePlan(record.id)}
          >
            生成方案
          </Button>
          <Button type="link" icon={<FileTextOutlined />}>
            报告
          </Button>
        </Space>
      ),
    },
  ]

  const issueColumns = [
    {
      title: '问题标题',
      dataIndex: 'title',
      key: 'title',
    },
    {
      title: '分类',
      dataIndex: 'category',
      key: 'category',
    },
    {
      title: '严重程度',
      dataIndex: 'severity',
      key: 'severity',
      render: (severity: string) => getSeverityTag(severity),
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      render: (status: string) => (
        <Tag color={status === 'resolved' ? 'success' : 'warning'}>
          {status === 'resolved' ? '已解决' : '待处理'}
        </Tag>
      ),
    },
  ]

  const tabItems = [
    {
      key: 'projects',
      label: '审计项目',
      children: (
        <>
          <Row justify="end" style={{ marginBottom: 16 }}>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => setModalVisible(true)}
            >
              新建项目
            </Button>
          </Row>
          <BatchOperations
            selectedKeys={selectedProjectKeys}
            onBatchDelete={handleBatchDeleteProjects}
            onBatchUpdate={handleBatchUpdateProjects}
          />
          <Table
            columns={projectColumns}
            dataSource={projects}
            rowKey="id"
            loading={loading}
            pagination={{ pageSize: 10 }}
            rowSelection={{
              selectedRowKeys: selectedProjectKeys,
              onChange: (keys) => setSelectedProjectKeys(keys),
            }}
          />
        </>
      ),
    },
    {
      key: 'issues',
      label: '审计问题',
      children: (
        <>
          <BatchOperations
            selectedKeys={selectedIssueKeys}
            onBatchDelete={handleBatchDeleteIssues}
            onBatchUpdate={handleBatchUpdateIssues}
          />
          <Table
            columns={issueColumns}
            dataSource={issues}
            rowKey="id"
            loading={loading}
            pagination={{ pageSize: 10 }}
            rowSelection={{
              selectedRowKeys: selectedIssueKeys,
              onChange: (keys) => setSelectedIssueKeys(keys),
            }}
          />
        </>
      ),
    },
  ]

  return (
    <div className="fade-in">
      <Title level={3} style={{ marginBottom: 24 }}>审计分析</Title>

      <Row gutter={16} style={{ marginBottom: 24 }}>
        <Col span={6}>
          <Card>
            <Statistic
              title="审计项目"
              value={projects.length}
              prefix={<FileTextOutlined />}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic
              title="待处理问题"
              value={12}
              prefix={<WarningOutlined />}
              valueStyle={{ color: '#faad14' }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic
              title="已解决问题"
              value={8}
              prefix={<CheckCircleOutlined />}
              valueStyle={{ color: '#52c41a' }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic
              title="完成率"
              value={40}
              suffix="%"
              prefix={<Progress type="circle" percent={40} width={50} />}
            />
          </Card>
        </Col>
      </Row>

      <Card>
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          items={tabItems}
        />
      </Card>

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

export default Audit
