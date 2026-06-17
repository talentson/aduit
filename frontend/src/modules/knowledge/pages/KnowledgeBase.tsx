import { useState, useEffect, useCallback } from 'react'
import {
  Card,
  Button,
  Input,
  Space,
  Tag,
  Modal,
  Form,
  Select,
  message,
  Tooltip,
  Popconfirm,
  Typography,
} from 'antd'
import {
  PlusOutlined,
  SearchOutlined,
  EditOutlined,
  DeleteOutlined,
  EyeOutlined,
  CloudUploadOutlined,
} from '@ant-design/icons'
import { knowledgeAPI } from '../../../api'
import { PageHeader, DataTable, UploadCard, ErrorBoundary, EmptyState, PageSkeleton } from '../../../components/common'
import type { DataTableColumn } from '../../../components/common/DataTable'
import type { Knowledge } from '../../../types'
import styles from './KnowledgeBase.module.css'

const { Paragraph } = Typography

const CATEGORIES = [
  { value: '审计准则', label: '审计准则', color: 'blue' },
  { value: '法律法规', label: '法律法规', color: 'green' },
  { value: '内部控制', label: '内部控制', color: 'orange' },
  { value: '财务管理', label: '财务管理', color: 'purple' },
  { value: '风险管理', label: '风险管理', color: 'red' },
  { value: '典型案例', label: '典型案例', color: 'cyan' },
]

function KnowledgeBase() {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<Knowledge[]>([])
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedCategory, setSelectedCategory] = useState<string>()
  const [modalVisible, setModalVisible] = useState(false)
  const [uploadVisible, setUploadVisible] = useState(false)
  const [editingItem, setEditingItem] = useState<Knowledge | null>(null)
  const [viewItem, setViewItem] = useState<Knowledge | null>(null)
  const [form] = Form.useForm()

  const fetchData = useCallback(async () => {
    setLoading(true)
    try {
      const response = await knowledgeAPI.getList({ limit: 100, category: selectedCategory })
      const result = response as any
      // 后端返回分页结构: { items: [], total, page, page_size }
      const itemsArray = Array.isArray(result?.items) ? result.items
        : Array.isArray(result?.data) ? result.data
        : Array.isArray(result) ? result : []
      setData(itemsArray)
    } catch (err) {
      console.error('[知识库] 加载失败:', err)
      message.error('加载知识库失败')
      setData([])
    } finally {
      setLoading(false)
    }
  }, [selectedCategory])

  useEffect(() => {
    fetchData()
  }, [fetchData])

  const handleSearch = useCallback(async () => {
    if (!searchQuery.trim()) {
      fetchData()
      return
    }
    setLoading(true)
    try {
      // 使用搜索 API（已内置 fallback: 向量搜索失败时回退到关键词搜索）
      const response = await knowledgeAPI.search({
        keyword: searchQuery,
        limit: 100,
        category: selectedCategory || null,
      })
      const result = response as any
      // 搜索返回: { total, results: [{id, title, content, category, score}] }
      const searchResults = Array.isArray(result?.results) ? result.results
        : Array.isArray(result?.items) ? result.items
        : Array.isArray(result) ? result : []
      setData(searchResults)
    } catch (err) {
      console.error('[知识库] 搜索失败:', err)
      message.error('搜索失败，请稍后重试')
      setData([])
    } finally {
      setLoading(false)
    }
  }, [searchQuery, selectedCategory, fetchData])

  const handleAdd = useCallback(() => {
    setEditingItem(null)
    form.resetFields()
    setModalVisible(true)
  }, [form])

  const handleEdit = useCallback((record: Knowledge) => {
    setEditingItem(record)
    form.setFieldsValue(record)
    setModalVisible(true)
  }, [form])

  const handleDelete = useCallback(async (id: string) => {
    try {
      await knowledgeAPI.deleteItem(id)
      message.success('删除成功')
      fetchData()
    } catch (err) {
      console.error('[知识库] 删除失败:', err)
      message.error('删除失败')
    }
  }, [fetchData])

  const handleSubmit = useCallback(async () => {
    try {
      const values = await form.validateFields()
      if (editingItem) {
        // 更新 — 对应 PUT /knowledge/items/{id}
        await knowledgeAPI.updateItem(editingItem.id, values)
        message.success('更新成功')
      } else {
        // 创建 — 对应 POST /knowledge/items
        await knowledgeAPI.create(values)
        message.success('创建成功')
      }
      setModalVisible(false)
      fetchData()
    } catch (err: any) {
      // 表单验证错误不提示
      if (err?.errorFields) return
      console.error('[知识库] 操作失败:', err)
      message.error(err?.message || '操作失败')
    }
  }, [form, editingItem, fetchData])

  const columns: DataTableColumn<Knowledge>[] = [
    {
      title: '标题',
      dataIndex: 'title',
      key: 'title',
      ellipsis: true,
      render: (text: string) => <strong>{text}</strong>,
    },
    {
      title: '分类',
      dataIndex: 'category',
      key: 'category',
      width: 120,
      render: (category: string) => {
        const cat = CATEGORIES.find((c) => c.value === category)
        return <Tag color={cat?.color}>{category}</Tag>
      },
    },
    {
      title: '标签',
      dataIndex: 'tags',
      key: 'tags',
      width: 200,
      render: (tags: string[]) => (
        <>
          {Array.isArray(tags) &&
            tags.slice(0, 3).map((tag) => (
              <Tag key={tag} style={{ marginBottom: 2 }}>
                {tag}
              </Tag>
            ))}
        </>
      ),
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 120,
    },
    {
      title: '操作',
      key: 'action',
      width: 150,
      fixed: 'right' as const,
      render: (_: unknown, record: Knowledge) => (
        <Space size="small">
          <Tooltip title="查看">
            <Button
              type="link"
              size="small"
              icon={<EyeOutlined />}
              onClick={() => setViewItem(record)}
            />
          </Tooltip>
          <Tooltip title="编辑">
            <Button
              type="link"
              size="small"
              icon={<EditOutlined />}
              onClick={() => handleEdit(record)}
            />
          </Tooltip>
          <Popconfirm title="确认删除?" onConfirm={() => handleDelete(record.id)}>
            <Tooltip title="删除">
              <Button type="link" size="small" danger icon={<DeleteOutlined />} />
            </Tooltip>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  if (loading && data.length === 0) {
    return <PageSkeleton layout="cards" headerTitle="知识库" />
  }

  return (
    <ErrorBoundary>
      <div className={styles.container}>
        <PageHeader
          title="知识库管理"
          subtitle="管理审计准则、法律法规、内部控制等知识内容"
          extra={
            <Space>
              <Button icon={<CloudUploadOutlined />} onClick={() => setUploadVisible(true)}>
                批量上传
              </Button>
              <Button type="primary" icon={<PlusOutlined />} onClick={handleAdd}>
                新建知识
              </Button>
            </Space>
          }
        />

        <Card className={styles.filterCard}>
          <Space>
            <Input
              placeholder="搜索知识库..."
              prefix={<SearchOutlined />}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onPressEnter={handleSearch}
              style={{ width: 300 }}
              allowClear
            />
            <Select
              placeholder="选择分类"
              style={{ width: 150 }}
              allowClear
              value={selectedCategory}
              onChange={setSelectedCategory}
              options={CATEGORIES}
            />
            <Button type="primary" icon={<SearchOutlined />} onClick={handleSearch}>
              搜索
            </Button>
          </Space>
        </Card>

        {!loading && data.length === 0 ? (
          <EmptyState
            description="暂无知识库数据"
            actionText="新建知识"
            onAction={handleAdd}
          />
        ) : (
          <DataTable
            columns={columns}
            data={data}
            loading={loading}
            rowKey="id"
            scroll={{ x: 1200, y: 'calc(100vh - 360px)' }}
            pagination={{ pageSize: 10, showSizeChanger: true, showTotal: (total: number) => `共 ${total} 条` }}
          />
        )}

        <Modal
          title={editingItem ? '编辑知识' : '新建知识'}
          open={modalVisible}
          onOk={handleSubmit}
          onCancel={() => setModalVisible(false)}
          width={600}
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
              <Select placeholder="选择分类" options={CATEGORIES} />
            </Form.Item>
            <Form.Item name="content" label="内容" rules={[{ required: true, message: '请输入内容' }]}>
              <Input.TextArea rows={6} placeholder="请输入知识内容" />
            </Form.Item>
            <Form.Item name="tags" label="标签">
              <Select mode="tags" placeholder="输入标签并回车" />
            </Form.Item>
          </Form>
        </Modal>

        <Modal
          title={viewItem?.title}
          open={!!viewItem}
          onCancel={() => setViewItem(null)}
          footer={null}
          width={600}
        >
          {viewItem && (
            <div>
              <Paragraph>
                <strong>分类：</strong>
                <Tag color={CATEGORIES.find((c) => c.value === viewItem.category)?.color}>
                  {viewItem.category}
                </Tag>
              </Paragraph>
              <Paragraph>
                <strong>标签：</strong>
                {viewItem.tags?.map((tag) => (
                  <Tag key={tag}>{tag}</Tag>
                ))}
              </Paragraph>
              <Paragraph>
                <strong>创建时间：</strong>
                {viewItem.created_at}
              </Paragraph>
              <Paragraph style={{ whiteSpace: 'pre-wrap' }}>{viewItem.content}</Paragraph>
            </div>
          )}
        </Modal>

        <Modal
          title="批量上传知识"
          open={uploadVisible}
          onCancel={() => setUploadVisible(false)}
          footer={null}
          width={500}
        >
          <UploadCard
            accept=".doc,.docx,.pdf,.txt"
            maxSize={20}
            onFilesReady={(files: File[]) => {
              message.info(`已选择 ${files.length} 个文件，批量上传功能需要后端支持`)
              setUploadVisible(false)
            }}
          />
        </Modal>
      </div>
    </ErrorBoundary>
  )
}

export default KnowledgeBase
