import { useState, useEffect, useRef, useCallback } from 'react'
import {
  Card,
  Tabs,
  Row,
  Col,
  Input,
  Button,
  Space,
  Tag,
  List,
  Avatar,
  Typography,
  Divider,
  Switch,
  Select,
  Table,
  Modal,
  Form,
  message,
  Spin,
  Empty,
  Statistic,
  Tooltip,
  Alert,
  Descriptions,
  Popconfirm,
} from 'antd'
import {
  RobotOutlined,
  UserOutlined,
  BookOutlined,
  ApartmentOutlined,
  SearchOutlined,
  SendOutlined,
  PlusOutlined,
  ReloadOutlined,
  ClearOutlined,
  EditOutlined,
  DeleteOutlined,
  EyeOutlined,
  SettingOutlined,
  CloudUploadOutlined,
  BulbOutlined,
  FileTextOutlined,
  AuditOutlined,
  BankOutlined,
} from '@ant-design/icons'
import axios from 'axios'

const { Title, Text, Paragraph } = Typography
const { TextArea } = Input

const API_BASE = '/api/v1'

interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: Date
  sources?: { type: string; title: string; id: string }[]
}

interface KnowledgeItem {
  knowledge_id: string
  title: string
  content: string
  category: string
  tags: string[]
  created_at: string
}

interface GraphNode {
  id: string
  name: string
  type: string
  properties: Record<string, any>
}

interface GraphEdge {
  id: string
  source: string
  target: string
  type: string
}

interface GraphData {
  nodes: GraphNode[]
  edges: GraphEdge[]
}

const categories = [
  { value: '审计准则', label: '审计准则', color: 'blue' },
  { value: '法律法规', label: '法律法规', color: 'green' },
  { value: '内部控制', label: '内部控制', color: 'orange' },
  { value: '财务管理', label: '财务管理', color: 'purple' },
  { value: '风险管理', label: '风险管理', color: 'red' },
  { value: '典型案例', label: '典型案例', color: 'cyan' },
]

const quickQuestions = [
  { icon: <AuditOutlined />, text: '如何发现资金挪用问题？', tag: '审计技巧' },
  { icon: <FileTextOutlined />, text: '审计报告的标准格式是什么？', tag: '文书规范' },
  { icon: <BankOutlined />, text: '银行流水异常有哪些特征？', tag: '银行分析' },
  { icon: <BookOutlined />, text: '哪些法规针对专项资金？', tag: '法规查询' },
]

function KnowledgeCenter() {
  const [activeTab, setActiveTab] = useState('ai-assistant')
  const [loading, setLoading] = useState(false)
  const [messages, setMessages] = useState<Message[]>([
    {
      id: 'welcome',
      role: 'assistant',
      content: '欢迎使用智能知识中心！我可以帮您：\n\n1. 查询审计法规和准则\n2. 分析审计案例\n3. 检索知识库内容\n4. 可视化知识图谱关系\n\n请输入您的问题，或点击下方快捷问题开始。',
      timestamp: new Date(),
    },
  ])
  const [inputValue, setInputValue] = useState('')
  const [selectedContext, setSelectedContext] = useState('general')
  const [useKnowledgeBase, setUseKnowledgeBase] = useState(true)
  const [useKnowledgeGraph, setUseKnowledgeGraph] = useState(true)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  const [knowledgeLoading, setKnowledgeLoading] = useState(false)
  const [knowledgeList, setKnowledgeList] = useState<KnowledgeItem[]>([])
  const [selectedCategory, setSelectedCategory] = useState<string>()
  const [searchQuery, setSearchQuery] = useState('')
  const [knowledgeModalVisible, setKnowledgeModalVisible] = useState(false)
  const [editingKnowledge, setEditingKnowledge] = useState<KnowledgeItem | null>(null)
  const [knowledgeForm] = Form.useForm()

  const [graphLoading, setGraphLoading] = useState(false)
  const [graphData, setGraphData] = useState<GraphData>({ nodes: [], edges: [] })
  const [graphSearchKeyword, setGraphSearchKeyword] = useState('')
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null)
  const [nodeDetailVisible, setNodeDetailVisible] = useState(false)

  const [stats, setStats] = useState({ knowledge: 0, graph: 0, documents: 0 })

  useEffect(() => {
    fetchStats()
    fetchKnowledgeList()
    fetchGraphData()
  }, [])

  useEffect(() => {
    if (activeTab === 'knowledge-base') {
      fetchKnowledgeList()
    } else if (activeTab === 'knowledge-graph') {
      fetchGraphData()
    }
  }, [activeTab, selectedCategory])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const fetchStats = async () => {
    try {
      const [kbRes, graphRes] = await Promise.all([
        axios.get(`${API_BASE}/knowledge/list`, { params: { limit: 1 } }),
        axios.get(`${API_BASE}/graph/stats`),
      ])
      setStats({
        knowledge: kbRes.data?.total || 0,
        graph: graphRes.data?.data?.nodes || 0,
        documents: 0,
      })
    } catch (error) {
      console.error('Failed to fetch stats:', error)
    }
  }

  const fetchKnowledgeList = useCallback(async () => {
    setKnowledgeLoading(true)
    try {
      const response = await axios.get(`${API_BASE}/knowledge/list`, {
        params: { limit: 100, category: selectedCategory },
      })
      const data = response.data?.data || []
      setKnowledgeList(Array.isArray(data) ? data : [])
    } catch (error) {
      console.error('Failed to fetch knowledge list:', error)
      setKnowledgeList([])
    } finally {
      setKnowledgeLoading(false)
    }
  }, [selectedCategory])

  const fetchGraphData = useCallback(async () => {
    setGraphLoading(true)
    try {
      const response = await axios.get(`${API_BASE}/graph`)
      const data = response.data?.data || { nodes: [], edges: [] }
      setGraphData(data)
    } catch (error) {
      console.error('Failed to fetch graph data:', error)
      setGraphData({ nodes: [], edges: [] })
    } finally {
      setGraphLoading(false)
    }
  }, [])

  const searchKnowledge = async (query: string) => {
    if (!query.trim()) return []
    try {
      const response = await axios.get(`${API_BASE}/knowledge/search`, {
        params: { query, limit: 5 },
      })
      return response.data?.data || []
    } catch (error) {
      console.error('Failed to search knowledge:', error)
      return []
    }
  }

  const searchGraphNodes = async (keyword: string) => {
    if (!keyword.trim()) return []
    try {
      const response = await axios.get(`${API_BASE}/graph/search`, {
        params: { keyword },
      })
      return response.data?.data || []
    } catch (error) {
      console.error('Failed to search graph:', error)
      return []
    }
  }

  const handleSendMessage = useCallback(async () => {
    if (!inputValue.trim()) return

    const userMessage: Message = {
      id: Date.now().toString(),
      role: 'user',
      content: inputValue,
      timestamp: new Date(),
    }
    setMessages(prev => [...prev, userMessage])
    setInputValue('')
    setLoading(true)

    try {
      const context: Record<string, any> = {
        type: selectedContext,
        useKnowledgeBase,
        useKnowledgeGraph,
      }

      let knowledgeResults: any[] = []
      let graphResults: any[] = []
      let sources: { type: string; title: string; id: string }[] = []

      if (useKnowledgeBase) {
        knowledgeResults = await searchKnowledge(inputValue)
        if (knowledgeResults.length > 0) {
          context.knowledgeContext = knowledgeResults
          sources.push(
            ...knowledgeResults.slice(0, 3).map((k: any) => ({
              type: 'knowledge',
              title: k.title || k.name || 'Knowledge',
              id: k.knowledge_id || k.id,
            }))
          )
        }
      }

      if (useKnowledgeGraph) {
        graphResults = await searchGraphNodes(inputValue)
        if (graphResults.length > 0) {
          context.graphContext = graphResults
          sources.push(
            ...graphResults.slice(0, 2).map((n: any) => ({
              type: 'graph',
              title: n.name || n.id,
              id: n.id,
            }))
          )
        }
      }

      const response = await axios.post(`${API_BASE}/ai/chat`, null, {
        params: { query: inputValue, context }
      })

      const assistantMessage: Message = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: response.data?.data?.response || response.data?.data?.content || '抱歉，我无法处理您的请求。',
        timestamp: new Date(),
        sources,
      }
      setMessages(prev => [...prev, assistantMessage])
    } catch (error: any) {
      const errorMessage: Message = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: error.response?.data?.detail || 'Sorry, the service is temporarily unavailable. Please try again later.',
        timestamp: new Date(),
      }
      setMessages(prev => [...prev, errorMessage])
    } finally {
      setLoading(false)
    }
  }, [inputValue, selectedContext, useKnowledgeBase, useKnowledgeGraph])

  const handleQuickQuestion = (question: string) => {
    setInputValue(question)
    setTimeout(() => handleSendMessage(), 100)
  }

  const handleClearChat = () => {
    setMessages([
      {
        id: 'welcome',
        role: 'assistant',
        content: 'Conversation cleared. Please start a new conversation!',
        timestamp: new Date(),
      },
    ])
  }

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSendMessage()
    }
  }

  const handleAddKnowledge = () => {
    setEditingKnowledge(null)
    knowledgeForm.resetFields()
    setKnowledgeModalVisible(true)
  }

  const handleEditKnowledge = (record: KnowledgeItem) => {
    setEditingKnowledge(record)
    knowledgeForm.setFieldsValue(record)
    setKnowledgeModalVisible(true)
  }

  const handleSaveKnowledge = async () => {
    try {
      const values = await knowledgeForm.validateFields()
      if (editingKnowledge) {
        await axios.put(`${API_BASE}/knowledge/${editingKnowledge.knowledge_id}`, values)
        message.success('Updated successfully')
      } else {
        await axios.post(`${API_BASE}/knowledge/add`, null, { params: values })
        message.success('Added successfully')
      }
      setKnowledgeModalVisible(false)
      fetchKnowledgeList()
      fetchStats()
    } catch (error) {
      message.error('Operation failed')
    }
  }

  const handleDeleteKnowledge = async (id: string) => {
    try {
      await axios.delete(`${API_BASE}/knowledge/${id}`)
      message.success('Deleted successfully')
      fetchKnowledgeList()
      fetchStats()
    } catch (error) {
      message.error('Delete failed')
    }
  }

  const handleSearchKnowledge = () => {
    if (searchQuery.trim()) {
      setKnowledgeLoading(true)
      axios
        .get(`${API_BASE}/knowledge/search`, { params: { query: searchQuery, limit: 100 } })
        .then(res => {
          const data = res.data?.data || []
          setKnowledgeList(Array.isArray(data) ? data : [])
        })
        .catch(() => message.error('Search failed'))
        .finally(() => setKnowledgeLoading(false))
    } else {
      fetchKnowledgeList()
    }
  }

  const handleNodeClick = (node: GraphNode) => {
    setSelectedNode(node)
    setNodeDetailVisible(true)
  }

  const handleGraphSearch = () => {
    if (graphSearchKeyword.trim()) {
      setGraphLoading(true)
      axios
        .get(`${API_BASE}/graph/search`, { params: { keyword: graphSearchKeyword } })
        .then(res => {
          const nodes = res.data?.data || []
          if (nodes.length > 0) {
            setGraphData(prev => ({
              ...prev,
              nodes: nodes,
            }))
          }
        })
        .catch(() => message.error('Search failed'))
        .finally(() => setGraphLoading(false))
    } else {
      fetchGraphData()
    }
  }

  const knowledgeColumns = [
    {
      title: 'Title',
      dataIndex: 'title',
      key: 'title',
      ellipsis: true,
      render: (text: string) => <strong>{text}</strong>,
    },
    {
      title: 'Category',
      dataIndex: 'category',
      key: 'category',
      width: 120,
      render: (category: string) => {
        const cat = categories.find(c => c.value === category)
        return <Tag color={cat?.color}>{category}</Tag>
      },
    },
    {
      title: 'Tags',
      dataIndex: 'tags',
      key: 'tags',
      width: 200,
      render: (tags: string[]) => (
        <>
          {Array.isArray(tags) && tags.slice(0, 3).map(tag => (
            <Tag key={tag} style={{ marginBottom: 2 }}>{tag}</Tag>
          ))}
        </>
      ),
    },
    {
      title: 'Created',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 120,
    },
    {
      title: 'Actions',
      key: 'action',
      width: 150,
      render: (_: any, record: KnowledgeItem) => (
        <Space size="small">
          <Tooltip title="View">
            <Button type="link" size="small" icon={<EyeOutlined />} onClick={() => {
              Modal.info({
                title: record.title,
                content: (
                  <div>
                    <Paragraph><strong>Category:</strong> {record.category}</Paragraph>
                    <Paragraph><strong>Tags:</strong> {record.tags?.join(', ')}</Paragraph>
                    <Divider />
                    <Paragraph ellipsis={{ rows: 10, expandable: true, symbol: 'more' }}>
                      {record.content}
                    </Paragraph>
                  </div>
                ),
                width: 600,
              })
            }} />
          </Tooltip>
          <Tooltip title="Edit">
            <Button type="link" size="small" icon={<EditOutlined />} onClick={() => handleEditKnowledge(record)} />
          </Tooltip>
          <Popconfirm title="Confirm delete?" onConfirm={() => handleDeleteKnowledge(record.knowledge_id)}>
            <Tooltip title="Delete">
              <Button type="link" size="small" danger icon={<DeleteOutlined />} />
            </Tooltip>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  const renderGraphVisualization = () => {
    const nodes = graphData.nodes || []
    const edges = graphData.edges || []

    return (
      <div style={{ height: 'calc(100vh - 400px)', overflow: 'auto', background: '#fafafa', borderRadius: 8, padding: 16 }}>
        {graphLoading ? (
          <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100%' }}>
            <Spin size="large" tip="Loading knowledge graph..." />
          </div>
        ) : nodes.length === 0 ? (
          <Empty description="No graph data available" />
        ) : (
          <Row gutter={[16, 16]}>
            {nodes.map((node, index) => (
              <Col span={6} key={node.id || index}>
                <Card
                  hoverable
                  size="small"
                  onClick={() => handleNodeClick(node)}
                  style={{ cursor: 'pointer' }}
                >
                  <Space direction="vertical" style={{ width: '100%' }}>
                    <Text strong ellipsis>{node.name}</Text>
                    <Tag color="blue">{node.type}</Tag>
                    {node.properties && Object.keys(node.properties).length > 0 && (
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {Object.keys(node.properties).length} properties
                      </Text>
                    )}
                  </Space>
                </Card>
              </Col>
            ))}
          </Row>
        )}
      </div>
    )
  }

  const contextPresets = [
    { value: 'general', label: 'General' },
    { value: 'audit', label: 'Audit Analysis' },
    { value: 'regulation', label: 'Regulation Query' },
    { value: 'case', label: 'Case Study' },
  ]

  return (
    <div className="knowledge-center-container fade-in" style={{ padding: 24, background: '#f0f2f5', minHeight: '100vh' }}>
      <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
        <Col span={6}>
          <Card size="small">
            <Statistic 
              title="Knowledge Items" 
              value={stats.knowledge} 
              prefix={<BookOutlined />} 
              valueStyle={{ color: '#1890ff' }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic 
              title="Graph Nodes" 
              value={stats.graph} 
              prefix={<ApartmentOutlined />} 
              valueStyle={{ color: '#52c41a' }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic 
              title="AI Queries" 
              value={messages.filter(m => m.role === 'user').length} 
              prefix={<RobotOutlined />} 
              valueStyle={{ color: '#722ed1' }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small">
            <Statistic 
              title="Sources Referenced" 
              value={messages.reduce((acc, m) => acc + (m.sources?.length || 0), 0)} 
              prefix={<FileTextOutlined />} 
              valueStyle={{ color: '#fa8c16' }}
            />
          </Card>
        </Col>
      </Row>

      <Card style={{ height: 'calc(100vh - 200px)' }}>
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          size="large"
          tabBarExtraContent={
            <Space>
              <Button icon={<ReloadOutlined />} onClick={() => {
                fetchStats()
                fetchKnowledgeList()
                fetchGraphData()
              }}>
                Refresh
              </Button>
            </Space>
          }
        >
          <Tabs.TabPane
            tab={<span><RobotOutlined />AI Assistant</span>}
            key="ai-assistant"
          >
            <Row gutter={16} style={{ height: 'calc(100vh - 320px)' }}>
              <Col span={18}>
                <Card
                  size="small"
                  style={{ height: '100%', display: 'flex', flexDirection: 'column' }}
                  bodyStyle={{ flex: 1, overflow: 'auto', padding: 16 }}
                >
                  <List
                    dataSource={messages}
                    renderItem={item => (
                      <div
                        style={{
                          display: 'flex',
                          justifyContent: item.role === 'user' ? 'flex-end' : 'flex-start',
                          marginBottom: 16,
                        }}
                      >
                        <Space
                          align="start"
                          style={{
                            flexDirection: item.role === 'user' ? 'row-reverse' : 'row',
                            maxWidth: '85%',
                          }}
                        >
                          <Avatar
                            icon={item.role === 'user' ? <UserOutlined /> : <RobotOutlined />}
                            style={{
                              backgroundColor: item.role === 'user' ? '#1890ff' : '#52c41a',
                            }}
                          />
                          <div>
                            <Card
                              size="small"
                              style={{
                                backgroundColor: item.role === 'user' ? '#e6f7ff' : '#f6ffed',
                                borderColor: item.role === 'user' ? '#91d5ff' : '#b7eb8f',
                              }}
                            >
                              <Paragraph style={{ margin: 0, whiteSpace: 'pre-wrap' }}>{item.content}</Paragraph>
                              {item.sources && item.sources.length > 0 && (
                                <>
                                  <Divider style={{ margin: '12px 0 8px' }} />
                                  <Space wrap size={[4, 4]}>
                                    <Text type="secondary" style={{ fontSize: 11 }}>Sources:</Text>
                                    {item.sources.map((source, idx) => (
                                      <Tag
                                        key={idx}
                                        color={source.type === 'knowledge' ? 'blue' : 'purple'}
                                        style={{ cursor: 'pointer' }}
                                        onClick={() => {
                                          if (source.type === 'knowledge') {
                                            setActiveTab('knowledge-base')
                                          } else {
                                            setActiveTab('knowledge-graph')
                                          }
                                        }}
                                      >
                                        {source.type === 'knowledge' ? <BookOutlined /> : <ApartmentOutlined />} {source.title}
                                      </Tag>
                                    ))}
                                  </Space>
                                </>
                              )}
                              <div style={{ marginTop: 8 }}>
                                <Text type="secondary" style={{ fontSize: 11 }}>
                                  {item.timestamp.toLocaleTimeString()}
                                </Text>
                              </div>
                            </Card>
                          </div>
                        </Space>
                      </div>
                    )}
                  />
                  <div ref={messagesEndRef} />
                </Card>

                <Card size="small" style={{ marginTop: 16 }}>
                  <Row gutter={16} align="middle">
                    <Col>
                      <Space>
                        <Text strong>Context:</Text>
                        <Select value={selectedContext} onChange={setSelectedContext} options={contextPresets} style={{ width: 140 }} />
                      </Space>
                    </Col>
                    <Col>
                      <Space>
                        <Switch checked={useKnowledgeBase} onChange={setUseKnowledgeBase} size="small" />
                        <Text>Knowledge Base</Text>
                      </Space>
                    </Col>
                    <Col>
                      <Space>
                        <Switch checked={useKnowledgeGraph} onChange={setUseKnowledgeGraph} size="small" />
                        <Text>Knowledge Graph</Text>
                      </Space>
                    </Col>
                    <Col flex="auto" />
                    <Col>
                      <Button icon={<ClearOutlined />} onClick={handleClearChat}>Clear</Button>
                    </Col>
                  </Row>
                  <Divider style={{ margin: '12px 0' }} />
                  <Space.Compact style={{ width: '100%' }}>
                    <TextArea
                      value={inputValue}
                      onChange={e => setInputValue(e.target.value)}
                      onKeyPress={handleKeyPress}
                      placeholder="Enter your question, press Enter to send..."
                      autoSize={{ minRows: 1, maxRows: 4 }}
                      style={{ flex: 1 }}
                    />
                    <Button type="primary" icon={<SendOutlined />} onClick={handleSendMessage} loading={loading} disabled={!inputValue.trim()}>
                      Send
                    </Button>
                  </Space.Compact>
                </Card>
              </Col>

              <Col span={6}>
                <Card title={<Space><BulbOutlined />Quick Questions</Space>} size="small" style={{ marginBottom: 16 }}>
                  <List
                    size="small"
                    dataSource={quickQuestions}
                    renderItem={item => (
                      <List.Item style={{ padding: '8px 0' }}>
                        <Button type="link" onClick={() => handleQuickQuestion(item.text)} style={{ padding: 0, height: 'auto', textAlign: 'left' }}>
                          <Space>
                            {item.icon}
                            <Text>{item.text}</Text>
                          </Space>
                        </Button>
                      </List.Item>
                    )}
                  />
                </Card>

                <Card title="Usage Tips" size="small">
                  <Space direction="vertical" size="small" style={{ width: '100%' }}>
                    <Alert message="Enable Knowledge Base to get relevant knowledge items" type="info" showIcon size="small" />
                    <Alert message="Enable Knowledge Graph to analyze entity relationships" type="info" showIcon size="small" />
                    <Divider style={{ margin: '8px 0' }} />
                    <Text type="secondary" style={{ fontSize: 12 }}>Supported query types:</Text>
                    <Space wrap size={[4, 4]}>
                      <Tag color="blue">Regulation Query</Tag>
                      <Tag color="green">Case Analysis</Tag>
                      <Tag color="orange">Audit Tips</Tag>
                      <Tag color="purple">Document Standards</Tag>
                    </Space>
                  </Space>
                </Card>
              </Col>
            </Row>
          </Tabs.TabPane>

          <Tabs.TabPane
            tab={<span><BookOutlined />Knowledge Base</span>}
            key="knowledge-base"
          >
            <div style={{ marginBottom: 16 }}>
              <Row gutter={16}>
                <Col flex="auto">
                  <Space>
                    <Input
                      placeholder="Search knowledge..."
                      prefix={<SearchOutlined />}
                      value={searchQuery}
                      onChange={e => setSearchQuery(e.target.value)}
                      onPressEnter={handleSearchKnowledge}
                      style={{ width: 300 }}
                    />
                    <Select
                      placeholder="Select category"
                      style={{ width: 150 }}
                      allowClear
                      value={selectedCategory}
                      onChange={setSelectedCategory}
                      options={categories}
                    />
                    <Button type="primary" icon={<SearchOutlined />} onClick={handleSearchKnowledge}>
                      Search
                    </Button>
                  </Space>
                </Col>
                <Col>
                  <Space>
                    <Button icon={<CloudUploadOutlined />}>Batch Upload</Button>
                    <Button type="primary" icon={<PlusOutlined />} onClick={handleAddKnowledge}>
                      Add Knowledge
                    </Button>
                  </Space>
                </Col>
              </Row>
            </div>

            <Table
              columns={knowledgeColumns}
              dataSource={knowledgeList}
              rowKey="knowledge_id"
              loading={knowledgeLoading}
              pagination={{ pageSize: 10, showSizeChanger: true, showTotal: total => `Total ${total} items` }}
              scroll={{ y: 'calc(100vh - 450px)' }}
            />
          </Tabs.TabPane>

          <Tabs.TabPane
            tab={<span><ApartmentOutlined />Knowledge Graph</span>}
            key="knowledge-graph"
          >
            <div style={{ marginBottom: 16 }}>
              <Row gutter={16}>
                <Col flex="auto">
                  <Space>
                    <Input
                      placeholder="Search graph nodes..."
                      prefix={<SearchOutlined />}
                      value={graphSearchKeyword}
                      onChange={e => setGraphSearchKeyword(e.target.value)}
                      onPressEnter={handleGraphSearch}
                      style={{ width: 300 }}
                    />
                    <Button type="primary" icon={<SearchOutlined />} onClick={handleGraphSearch}>
                      Search
                    </Button>
                  </Space>
                </Col>
                <Col>
                  <Space>
                    <Button icon={<PlusOutlined />}>Add Node</Button>
                    <Button icon={<SettingOutlined />}>Graph Settings</Button>
                    <Button icon={<ReloadOutlined />} onClick={fetchGraphData}>Refresh</Button>
                  </Space>
                </Col>
              </Row>
            </div>

            {renderGraphVisualization()}

            <Modal
              title="Node Details"
              open={nodeDetailVisible}
              onCancel={() => setNodeDetailVisible(false)}
              footer={[
                <Button key="close" onClick={() => setNodeDetailVisible(false)}>Close</Button>,
              ]}
              width={600}
            >
              {selectedNode && (
                <Descriptions bordered column={1}>
                  <Descriptions.Item label="ID">{selectedNode.id}</Descriptions.Item>
                  <Descriptions.Item label="Name">{selectedNode.name}</Descriptions.Item>
                  <Descriptions.Item label="Type">{selectedNode.type}</Descriptions.Item>
                  {selectedNode.properties && Object.entries(selectedNode.properties).map(([key, value]) => (
                    <Descriptions.Item key={key} label={key}>
                      {typeof value === 'object' ? JSON.stringify(value) : String(value)}
                    </Descriptions.Item>
                  ))}
                </Descriptions>
              )}
            </Modal>
          </Tabs.TabPane>
        </Tabs>
      </Card>

      <Modal
        title={editingKnowledge ? 'Edit Knowledge' : 'Add Knowledge'}
        open={knowledgeModalVisible}
        onOk={handleSaveKnowledge}
        onCancel={() => setKnowledgeModalVisible(false)}
        width={600}
      >
        <Form form={knowledgeForm} layout="vertical">
          <Form.Item name="title" label="Title" rules={[{ required: true, message: 'Please enter title' }]}>
            <Input placeholder="Enter knowledge title" />
          </Form.Item>
          <Form.Item name="category" label="Category" rules={[{ required: true, message: 'Please select category' }]}>
            <Select placeholder="Select category" options={categories} />
          </Form.Item>
          <Form.Item name="content" label="Content" rules={[{ required: true, message: 'Please enter content' }]}>
            <TextArea rows={6} placeholder="Enter knowledge content" />
          </Form.Item>
          <Form.Item name="tags" label="Tags">
            <Select mode="tags" placeholder="Enter tags and press Enter" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

export default KnowledgeCenter
