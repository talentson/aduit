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
  Popconfirm,
  Steps,
  Descriptions,
  Divider,
  Tag,
} from 'antd'
import {
  PlusOutlined,
  FileTextOutlined,
  EditOutlined,
  DeleteOutlined,
  DownloadOutlined,
  SyncOutlined,
  RocketOutlined,
} from '@ant-design/icons'
import { workingPaperAPI } from '../../../api'
import type { ColumnsType } from 'antd/es/table'
import { PageHeader, DataTable, PageSkeleton } from '../../../components/common'
import type { DataTableColumn } from '../../../components/common/DataTable'
import styles from './WorkingPaper.module.css'

interface WorkingPaper {
  id: string
  forensics_id?: string
  project_name: string
  template: string
  status: 'draft' | 'generating' | 'completed'
  created_at: string
  updated_at: string
}

const templateOptions = [
  { value: 'standard', label: '标准模板' },
  { value: 'detailed', label: '详细模板' },
  { value: 'simple', label: '简化模板' },
]

const templatePreview: Record<string, string[]> = {
  standard: ['基本信息', '审计目标', '审计范围', '审计程序', '审计证据', '审计发现', '审计结论', '附件'],
  detailed: ['项目概况', '审计依据', '审计方法', '审计内容', '问题清单', '法规引用', '整改建议', '底稿附件'],
  simple: ['事实描述', '证据清单', '初步结论'],
}

const statusMap: Record<string, { color: string; text: string }> = {
  draft: { color: 'default', text: '草稿' },
  generating: { color: 'processing', text: '生成中' },
  completed: { color: 'success', text: '已完成' },
}

export default function WorkingPaper() {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<WorkingPaper[]>([])
  const [modalVisible, setModalVisible] = useState(false)
  const [previewVisible, setPreviewVisible] = useState(false)
  const [selectedItem, setSelectedItem] = useState<WorkingPaper | null>(null)
  const [form] = Form.useForm()
  const [generating, setGenerating] = useState(false)
  const [currentStep, setCurrentStep] = useState(0)

  useEffect(() => {
    fetchData()
  }, [])

  const fetchData = async () => {
    setLoading(true)
    try {
      const response = await workingPaperAPI.list()
      const papers = (response as any)?.papers || (response as any)?.data || response || []
      setData(Array.isArray(papers) ? papers : [])
    } catch {
      message.error('获取数据失败')
      setData([])
    } finally {
      setLoading(false)
    }
  }

  const handleCreate = () => {
    setSelectedItem(null)
    form.resetFields()
    setModalVisible(true)
    setCurrentStep(0)
  }

  const handleEdit = (record: WorkingPaper) => {
    setSelectedItem(record)
    form.setFieldsValue(record)
    setModalVisible(true)
  }

  const handlePreview = (record: WorkingPaper) => {
    setSelectedItem(record)
    setPreviewVisible(true)
  }

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields()
      if (selectedItem) {
        await workingPaperAPI.update(selectedItem.id, values)
        message.success('更新成功')
      } else {
        await workingPaperAPI.generateFromForensics(values.forensics_id, values.template)
        message.success('工作底稿生成成功')
      }
      setModalVisible(false)
      fetchData()
    } catch {
      message.error('操作失败')
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await workingPaperAPI.delete(id)
      message.success('删除成功')
      fetchData()
    } catch {
      message.error('删除失败')
    }
  }

  const handleGenerateFromForensics = async () => {
    try {
      const values = await form.validateFields()
      if (!values.forensics_id) {
        message.error('请选择取证单')
        return
      }
      setGenerating(true)
      setCurrentStep(1)
      await workingPaperAPI.generateFromForensics(values.forensics_id, values.template)
      setCurrentStep(2)
      message.success('工作底稿生成完成')
      setGenerating(false)
      setModalVisible(false)
      fetchData()
    } catch {
      message.error('生成失败')
      setGenerating(false)
    }
  }

  const columns: DataTableColumn<WorkingPaper>[] = [
    {
      title: 'ID',
      dataIndex: 'id',
      key: 'id',
      width: 100,
      render: (id: string) => <Tag>{id}</Tag>,
    },
    {
      title: '关联取证单',
      dataIndex: 'forensics_id',
      key: 'forensics_id',
      width: 120,
      render: (id: string) => id ? <Tag color="blue">{id}</Tag> : <span style={{ color: '#8c8c8c' }}>无</span>,
    },
    {
      title: '项目名称',
      dataIndex: 'project_name',
      key: 'project_name',
      ellipsis: true,
    },
    {
      title: '模板',
      dataIndex: 'template',
      key: 'template',
      width: 100,
      render: (template: string) => {
        const t = templateOptions.find(opt => opt.value === template)
        return <Tag>{t?.label || template}</Tag>
      },
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => {
        const s = statusMap[status] || { color: 'default', text: status }
        return <Tag color={s.color}>{s.text}</Tag>
      },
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
      width: 200,
      render: (_: unknown, record: WorkingPaper) => (
        <Space size="small">
          <Button type="link" size="small" icon={<FileTextOutlined />} onClick={() => handlePreview(record)}>
            预览
          </Button>
          <Button type="link" size="small" icon={<EditOutlined />} onClick={() => handleEdit(record)}>
            编辑
          </Button>
          <Popconfirm title="确认删除?" onConfirm={() => handleDelete(record.id)}>
            <Button type="link" size="small" danger icon={<DeleteOutlined />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  if (loading && data.length === 0) {
    return <PageSkeleton layout="table" headerTitle="审计工作底稿" />
  }

  return (
    <div className={styles.container}>
      <PageHeader
        title="审计工作底稿"
        extra={
          <Space>
            <Button icon={<SyncOutlined />} onClick={fetchData}>
              刷新
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={handleCreate}>
              生成工作底稿
            </Button>
          </Space>
        }
      />

      <div className={styles.section}>
        <Card>
          <DataTable<WorkingPaper>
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
        title="生成工作底稿"
        open={modalVisible}
        onOk={handleSubmit}
        onCancel={() => setModalVisible(false)}
        width={700}
        footer={
          selectedItem
            ? [
                <Button key="cancel" onClick={() => setModalVisible(false)}>取消</Button>,
                <Button key="submit" type="primary" onClick={handleSubmit}>保存</Button>,
              ]
            : [
                <Button key="cancel" onClick={() => setModalVisible(false)}>取消</Button>,
                <Button
                  key="generate"
                  type="primary"
                  icon={<RocketOutlined />}
                  loading={generating}
                  onClick={handleGenerateFromForensics}
                >
                  从取证单生成
                </Button>,
              ]
        }
      >
        <Steps current={currentStep} style={{ marginBottom: 24 }}>
          <Steps.Step title="选择来源" />
          <Steps.Step title="生成中" />
          <Steps.Step title="完成" />
        </Steps>

        <Form form={form} layout="vertical">
          <Form.Item label="来源类型" name="source_type" rules={[{ required: true }]}>
            <Select
              placeholder="选择底稿来源"
              options={[
                { value: 'forensics', label: '从取证单生成' },
                { value: 'custom', label: '自定义创建' },
              ]}
            />
          </Form.Item>

          <Form.Item label="关联取证单" name="forensics_id">
            <Select
              placeholder="请选择取证单"
              options={[
                { value: 'FR-001', label: 'FR-001 - 2024年度财务审计' },
                { value: 'FR-002', label: 'FR-002 - 内部控制审计' },
                { value: 'FR-003', label: 'FR-003 - 专项审计调查' },
              ]}
            />
          </Form.Item>

          <Form.Item label="项目名称" name="project_name" rules={[{ required: true, message: '请输入项目名称' }]}>
            <Input placeholder="请输入项目名称" />
          </Form.Item>

          <Form.Item label="模板选择" name="template" rules={[{ required: true, message: '请选择模板' }]}>
            <Select placeholder="选择底稿模板" options={templateOptions} />
          </Form.Item>

          <Divider />

          <h5>模板预览</h5>
          <Card size="small" style={{ background: '#fafafa' }}>
            <Space direction="vertical" wrap>
              {(form.getFieldValue('template')
                ? templatePreview[form.getFieldValue('template') as string] ?? templatePreview.standard
                : templatePreview.standard
              )?.map((item, index) => (
                <Tag key={index} style={{ marginBottom: 4 }}>{item}</Tag>
              ))}
            </Space>
          </Card>
        </Form>
      </Modal>

      <Modal
        title="工作底稿预览"
        open={previewVisible}
        onCancel={() => setPreviewVisible(false)}
        footer={[
          <Button key="close" onClick={() => setPreviewVisible(false)}>关闭</Button>,
          <Button key="export" type="primary" icon={<DownloadOutlined />}>导出</Button>,
        ]}
        width={800}
      >
        {selectedItem && (
          <div>
            <Descriptions bordered column={2} style={{ marginBottom: 16 }}>
              <Descriptions.Item label="底稿编号">{selectedItem.id}</Descriptions.Item>
              <Descriptions.Item label="关联取证单">{selectedItem.forensics_id || '无'}</Descriptions.Item>
              <Descriptions.Item label="项目名称">{selectedItem.project_name}</Descriptions.Item>
              <Descriptions.Item label="模板">
                {templateOptions.find(t => t.value === selectedItem.template)?.label}
              </Descriptions.Item>
              <Descriptions.Item label="状态">
                <Tag color={statusMap[selectedItem.status]?.color ?? 'default'}>{statusMap[selectedItem.status]?.text ?? selectedItem.status}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="创建时间">{selectedItem.created_at}</Descriptions.Item>
            </Descriptions>

            <Divider>模板内容</Divider>

            <Card size="small">
              <h5>一、基本信息</h5>
              <p>审计项目：{selectedItem.project_name}</p>
              <p>审计期间：2023年度</p>
              <p>被审计单位：某财政局</p>
            </Card>

            <Card size="small" style={{ marginTop: 16 }}>
              <h5>二、审计目标</h5>
              <p>验证财务报表的真实性、合法性和效益性</p>
            </Card>

            <Card size="small" style={{ marginTop: 16 }}>
              <h5>三、审计程序</h5>
              <p>1. 内部控制测试</p>
              <p>2. 实质性程序</p>
              <p>3. 数据分析</p>
            </Card>
          </div>
        )}
      </Modal>
    </div>
  )
}
