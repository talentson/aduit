import { useState, useRef, useEffect } from 'react'
import {
  Card,
  Input,
  Button,
  List,
  Avatar,
  Space,
  Typography,
  Spin,
  Row,
  Col,
  Tag,
  message,
  Select,
  Divider,
} from 'antd'
import {
  SendOutlined,
  RobotOutlined,
  UserOutlined,
  BulbOutlined,
  FileTextOutlined,
  AuditOutlined,
  BankOutlined,
  BookOutlined,
  SyncOutlined,
  ClearOutlined,
} from '@ant-design/icons'
import { aiAPI } from '../services/api'

const { Title, Text } = Typography
const { TextArea } = Input

interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: Date
  context?: {
    type?: string
    id?: string
  }
}

const quickQuestions = [
  { icon: <AuditOutlined />, text: '如何发现资金挪用问题？', tag: '审计技巧' },
  { icon: <FileTextOutlined />, text: '审计报告的标准格式是什么？', tag: '文书规范' },
  { icon: <BankOutlined />, text: '银行流水异常有哪些特征？', tag: '银行分析' },
  { icon: <BookOutlined />, text: '哪些法规针对专项资金的？', tag: '法规查询' },
]

const contextPresets = [
  { value: 'none', label: '无特定上下文' },
  { value: 'audit', label: '审计分析' },
  { value: 'knowledge', label: '知识库' },
  { value: 'document', label: '文档处理' },
  { value: 'bank_flow', label: '银行流水' },
]

function AIAssistant() {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: 'welcome',
      role: 'assistant',
      content: '您好！我是审计AI助手，可以帮助您：\n\n• 解答审计相关问题\n• 提供审计技巧和建议\n• 辅助审计分析和决策\n• 解释审计法规政策\n\n请随时向我提问！',
      timestamp: new Date(),
    },
  ])
  const [inputValue, setInputValue] = useState('')
  const [loading, setLoading] = useState(false)
  const [selectedContext, setSelectedContext] = useState('none')
  const messagesEndRef = useRef<HTMLDivElement>(null)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  const handleSend = async () => {
    if (!inputValue.trim()) return

    const userMessage: Message = {
      id: Date.now().toString(),
      role: 'user',
      content: inputValue.trim(),
      timestamp: new Date(),
    }

    setMessages((prev) => [...prev, userMessage])
    setInputValue('')
    setLoading(true)

    try {
      const context: { audit_id?: string; knowledge_id?: string } = {}
      if (selectedContext === 'audit') context.audit_id = 'current'
      if (selectedContext === 'knowledge') context.knowledge_id = 'current'

      const response = await aiAPI.chat(userMessage.content, context)

      const assistantMessage: Message = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: response.data?.response || response.data || '抱歉，我无法处理这个请求。',
        timestamp: new Date(),
        context: { type: selectedContext },
      }

      setMessages((prev) => [...prev, assistantMessage])
    } catch (error) {
      message.error('AI助手响应失败，请稍后重试')
      const errorMessage: Message = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: '抱歉，服务暂时不可用。请检查网络连接或稍后重试。',
        timestamp: new Date(),
      }
      setMessages((prev) => [...prev, errorMessage])
    } finally {
      setLoading(false)
    }
  }

  const handleQuickQuestion = (question: string) => {
    setInputValue(question)
  }

  const handleClear = () => {
    setMessages([
      {
        id: 'welcome',
        role: 'assistant',
        content: '对话已清空。请开始新的对话！',
        timestamp: new Date(),
      },
    ])
  }

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  const renderMessageContent = (content: string) => {
    return content.split('\n').map((line, i) => (
      <span key={i}>
        {line}
        {i < content.split('\n').length - 1 && <br />}
      </span>
    ))
  }

  return (
    <div className="ai-assistant-container fade-in">
      <Row gutter={24}>
        <Col span={18}>
          <Card
            className="chat-card"
            title={
              <Space>
                <RobotOutlined style={{ color: '#1890ff' }} />
                <span>AI审计助手</span>
              </Space>
            }
            extra={
              <Button
                type="text"
                icon={<ClearOutlined />}
                onClick={handleClear}
                title="清空对话"
              >
                清空
              </Button>
            }
            styles={{ body: { height: 'calc(100vh - 280px)', overflow: 'auto', padding: '16px' } }}
          >
            <List
              dataSource={messages}
              renderItem={(item) => (
                <List.Item
                  style={{
                    justifyContent: item.role === 'user' ? 'flex-end' : 'flex-start',
                    border: 'none',
                    padding: '8px 0',
                  }}
                >
                  <Space
                    align="start"
                    style={{
                      flexDirection: item.role === 'user' ? 'row-reverse' : 'row',
                      maxWidth: '80%',
                    }}
                  >
                    <Avatar
                      icon={item.role === 'user' ? <UserOutlined /> : <RobotOutlined />}
                      style={{
                        backgroundColor: item.role === 'user' ? '#1890ff' : '#52c41a',
                      }}
                    />
                    <Card
                      size="small"
                      style={{
                        backgroundColor: item.role === 'user' ? '#e6f7ff' : '#f6ffed',
                        borderColor: item.role === 'user' ? '#91d5ff' : '#b7eb8f',
                      }}
                    >
                      <Text>{renderMessageContent(item.content)}</Text>
                      <Divider style={{ margin: '8px 0' }} />
                      <Text type="secondary" style={{ fontSize: 11 }}>
                        {item.timestamp.toLocaleTimeString()}
                      </Text>
                    </Card>
                  </Space>
                </List.Item>
              )}
            />
            <div ref={messagesEndRef} />
          </Card>

          <Card style={{ marginTop: 16 }}>
            <Space direction="vertical" style={{ width: '100%' }} size="middle">
              <Space>
                <Text strong>上下文：</Text>
                <Select
                  value={selectedContext}
                  onChange={setSelectedContext}
                  options={contextPresets}
                  style={{ width: 160 }}
                />
              </Space>
              <Space.Compact style={{ width: '100%' }}>
                <TextArea
                  value={inputValue}
                  onChange={(e) => setInputValue(e.target.value)}
                  onKeyPress={handleKeyPress}
                  placeholder="输入您的问题，按Enter发送..."
                  autoSize={{ minRows: 1, maxRows: 4 }}
                  style={{ flex: 1 }}
                />
                <Button
                  type="primary"
                  icon={<SendOutlined />}
                  onClick={handleSend}
                  loading={loading}
                  disabled={!inputValue.trim()}
                >
                  发送
                </Button>
              </Space.Compact>
            </Space>
          </Card>
        </Col>

        <Col span={6}>
          <Card title={<Space><BulbOutlined />快捷问题</Space>}>
            <List
              dataSource={quickQuestions}
              renderItem={(item) => (
                <List.Item>
                  <Button
                    type="link"
                    onClick={() => handleQuickQuestion(item.text)}
                    style={{ padding: 0, height: 'auto', textAlign: 'left' }}
                  >
                    <Space>
                      {item.icon}
                      <Text>{item.text}</Text>
                    </Space>
                  </Button>
                </List.Item>
              )}
            />
          </Card>

          <Card title="使用提示" style={{ marginTop: 16 }}>
            <Space direction="vertical" size="small">
              <Tag color="blue">支持上下文</Tag>
              <Text type="secondary" style={{ fontSize: 12 }}>
                选择不同的上下文可以获得更精准的回答
              </Text>
              <Divider style={{ margin: '8px 0' }} />
              <Tag color="green">审计技巧</Tag>
              <Text type="secondary" style={{ fontSize: 12 }}>
                可以询问审计方法和发现问题的技巧
              </Text>
              <Divider style={{ margin: '8px 0' }} />
              <Tag color="orange">法规查询</Tag>
              <Text type="secondary" style={{ fontSize: 12 }}>
                可以询问相关法规的具体条款
              </Text>
            </Space>
          </Card>
        </Col>
      </Row>

      {loading && (
        <div style={{
          position: 'fixed',
          bottom: 100,
          left: '50%',
          transform: 'translateX(-50%)',
        }}>
          <Spin tip="AI正在思考..." />
        </div>
      )}

      <style>{`
        .ai-assistant-container {
          padding: 24px;
          background: #f0f2f5;
          min-height: 100vh;
        }
        .chat-card {
          height: calc(100vh - 280px);
        }
      `}</style>
    </div>
  )
}

export default AIAssistant