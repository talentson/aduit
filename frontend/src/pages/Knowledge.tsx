import { useState, useEffect } from 'react'
import {
  Card,
  Table,
  Button,
  Input,
  Space,
  Tag,
  Modal,
  Form,
  Select,
  message,
  Typography,
  Popconfirm,
  Row,
  Col,
  Upload,
} from 'antd'
import {
  PlusOutlined,
  SearchOutlined,
  EditOutlined,
  DeleteOutlined,
  UploadOutlined,
  FileTextOutlined,
} from '@ant-design/icons'
import { knowledgeAPI } from '../services/api'

const { Title } = Typography
const { TextArea } = Input

interface KnowledgeItem {
  knowledge_id: string
  title: string
  content: string
  category: string
  tags: string[]
  created_at: string
}

function Knowledge() {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<KnowledgeItem[]>([])
  const [searchText, setSearchText] = useState('')
  const [modalVisible, setModalVisible] = useState(false)
  const [editItem, setEditItem] = useState<KnowledgeItem | null>(null)
  const [form] = Form.useForm()

  const categories = [
    { value: '审计准则', label: '审计准则', color: 'blue' },
    { value: '法律法规', label: '法律法规', color: 'green' },
    { value: '内部控制', label: '内部控制', color: 'orange' },
    { value: '财务管理', label: '财务管理', color: 'purple' },
    { value: '风险管理', label: '风险管理', color: 'red' },
  ]

  useEffect(() => {
    fetchData()
  }, [])

  const fetchData = async () => {
    setLoading(true)
    try {
      const response = await knowledgeAPI.getList({ limit: 100 })
      const data = response.data?.data || response.data || []
      setData(Array.isArray(data) ? data : [])
    } catch (error) {
      message.error('加载知识库失败')
      // 模拟数据
      setData([
        {
          knowledge_id: '1',
          title: '审计准则第1101号',
          content: '审计准则内容...',
          category: '审计准则',
          tags: ['审计准则', '总纲'],
          created_at: '2024-01-15',
        },
      ])
    } finally {
      setLoading(false)
    }
  }

  const handleSearch = () => {
    // 搜索功能
    message.info(`搜索: ${searchText}`)
  }

  const handleAdd = () => {
    setEditItem(null)
    form.resetFields()
    setModalVisible(true)
  }

  const handleEdit = (record: KnowledgeItem) => {
    setEditItem(record)
    form.setFieldsValue(record)
    setModalVisible(true)
  }

  const handleDelete = async (id: string) => {
    try {
      await knowledgeAPI.delete(id)
      message.success('删除成功')
      fetchData()
    } catch (error) {
      message.error('删除失败')
    }
  }

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields()
      if (editItem) {
        await knowledgeAPI.update(editItem.knowledge_id, values)
        message.success('更新成功')
      } else {
        await knowledgeAPI.create(values)
        message.success('创建成功')
      }
      setModalVisible(false)
      fetchData()
    } catch (error) {
      message.error('操作失败')
    }
  }

  const columns = [
    {
      title: '标题',
      dataIndex: 'title',
      key: 'title',
      render: (text: string) => <strong>{text}</strong>,
    },
    {
      title: '分类',
      dataIndex: 'category',
      key: 'category',
      render: (category: string) => {
        const cat = categories.find((c) => c.value === category)
        return <Tag color={cat?.color}>{category}</Tag>
      },
    },
    {
      title: '标签',
      dataIndex: 'tags',
      key: 'tags',
      render: (tags: string[]) => (
        <>
          {Array.isArray(tags) && tags.map((tag) => (
            <Tag key={tag}>{tag}</Tag>
          ))}
        </>
      ),
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
    },
    {
      title: '操作',
      key: 'action',
      render: (_: any, record: KnowledgeItem) => (
        <Space>
          <Button
            type="link"
            icon={<EditOutlined />}
            onClick={() => handleEdit(record)}
          >
            编辑
          </Button>
          <Popconfirm
            title="确认删除?"
            onConfirm={() => handleDelete(record.knowledge_id)}
          >
            <Button type="link" danger icon={<DeleteOutlined />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  return (
    <div className="fade-in">
      <Title level={3} style={{ marginBottom: 24 }}>知识库管理</Title>

      <Card>
        <Row gutter={16} style={{ marginBottom: 16 }}>
          <Col flex="auto">
            <Space>
              <Input
                placeholder="搜索知识库..."
                prefix={<SearchOutlined />}
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                onPressEnter={handleSearch}
                style={{ width: 300 }}
              />
              <Select
                placeholder="选择分类"
                style={{ width: 150 }}
                allowClear
                options={categories}
              />
              <Button type="primary" onClick={handleSearch}>
                搜索
              </Button>
            </Space>
          </Col>
          <Col>
            <Space>
              <Upload>
                <Button icon={<UploadOutlined />}>批量上传</Button>
              </Upload>
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={handleAdd}
              >
                新建知识
              </Button>
            </Space>
          </Col>
        </Row>

        <Table
          columns={columns}
          dataSource={data}
          rowKey="knowledge_id"
          loading={loading}
          pagination={{ pageSize: 10 }}
        />
      </Card>

      <Modal
        title={editItem ? '编辑知识' : '新建知识'}
        open={modalVisible}
        onOk={handleSubmit}
        onCancel={() => setModalVisible(false)}
        width={700}
      >
        <Form form={form} layout="vertical">
          <Form.Item
            name="title"
            label="标题"
            rules={[{ required: true, message: '请输入标题' }]}
          >
            <Input placeholder="请输入知识标题" />
          </Form.Item>

          <Form.Item
            name="category"
            label="分类"
            rules={[{ required: true, message: '请选择分类' }]}
          >
            <Select
              placeholder="选择分类"
              options={categories}
            />
          </Form.Item>

          <Form.Item
            name="tags"
            label="标签"
          >
            <Select
              mode="tags"
              placeholder="输入标签并回车"
            />
          </Form.Item>

          <Form.Item
            name="content"
            label="内容"
            rules={[{ required: true, message: '请输入内容' }]}
          >
            <TextArea rows={8} placeholder="请输入知识内容" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

export default Knowledge
