import { useState, useRef, useEffect } from 'react'
import {
  Card,
  Input,
  Button,
  List,
  Avatar,
  Space,
  Typography,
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
  ClearOutlined,
} from '@ant-design/icons'
import { aiAPI } from '../../../api'
import { PageHeader } from '../../../components/common'
import styles from './AIAssistant.module.css'

const { Text } = Typography
const { TextArea } = Input

interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: Date
}

const QUICK_QUESTIONS = [
  { icon: <AuditOutlined />, text: '如何发现资金挪用问题？', tag: '审计技巧' },
  { icon: <FileTextOutlined />, text: '审计报告的标准格式是什么？', tag: '文书规范' },
  { icon: <BankOutlined />, text: '银行流水异常有哪些特征？', tag: '银行分析' },
  { icon: <BookOutlined />, text: '哪些法规针对专项资金的？', tag: '法规查询' },
]

const CONTEXT_PRESETS = [
  { value: 'none', label: '无特定上下文' },
  { value: 'audit', label: '审计分析' },
  { value: 'knowledge', label: '知识库' },
  { value: 'document', label: '文档处理' },
  { value: 'bank_flow', label: '银行流水' },
]

function AIAssistant() {
  const [messages, setMessages] = useState<ChatMessage[]>([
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

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const handleSend = async () => {
    if (!inputValue.trim()) return

    const userMessage: ChatMessage = {
      id: Date.now().toString(),
      role: 'user',
      content: inputValue.trim(),
      timestamp: new Date(),
    }

    setMessages((prev) => [...prev, userMessage])
    setInputValue('')
    setLoading(true)

    try {
      const context: Record<string, string> = {}
      if (selectedContext === 'audit') context.audit_id = 'current'
      if (selectedContext === 'knowledge') context.knowledge_id = 'current'

      const response = await aiAPI.chat({ message: userMessage.content, context: context.knowledge_id ? [context.knowledge_id] : undefined })
      const assistantMessage: ChatMessage = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: (response as any)?.response || (response as any)?.data || response?.answer || '抱歉，我无法处理这个请求。',
        timestamp: new Date(),
      }
      setMessages((prev) => [...prev, assistantMessage])
    } catch {
      message.error('AI助手响应失败，请稍后重试')
      setMessages((prev) => [
        ...prev,
        {
          id: (Date.now() + 1).toString(),
          role: 'assistant',
          content: '抱歉，服务暂时不可用。请检查网络连接或稍后重试。',
          timestamp: new Date(),
        },
      ])
    } finally {
      setLoading(false)
    }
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

  return (
    <div className={styles.container}>
      <PageHeader
        title="AI审计助手"
        subtitle="智能问答，辅助审计分析和决策"
        extra={
          <Button type="text" icon={<ClearOutlined />} onClick={handleClear}>
            清空对话
          </Button>
        }
      />

      <div className={styles.chatLayout}>
        <div className={styles.chatMain}>
          <Card className={styles.chatCard} bodyStyle={{ height: '100%', overflow: 'auto', padding: '16px' }}>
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
                      className={item.role === 'user' ? styles.userBubble : styles.assistantBubble}
                    >
                      <Text style={{ whiteSpace: 'pre-wrap' }}>{item.content}</Text>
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

          <Card className={styles.inputCard}>
            <Space direction="vertical" style={{ width: '100%' }} size="middle">
              <Space>
                <Text strong>上下文：</Text>
                <Select
                  value={selectedContext}
                  onChange={setSelectedContext}
                  options={CONTEXT_PRESETS}
                  style={{ width: 160 }}
                />
              </Space>
              <Space.Compact style={{ width: '100%' }}>
                <TextArea
                  value={inputValue}
                  onChange={(e) => setInputValue(e.target.value)}
                  onKeyDown={handleKeyPress}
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
        </div>

        <div className={styles.chatSidebar}>
          <Card title={<Space><BulbOutlined />快捷问题</Space>} size="small">
            <List
              dataSource={QUICK_QUESTIONS}
              renderItem={(item) => (
                <List.Item style={{ padding: '6px 0' }}>
                  <Button
                    type="link"
                    onClick={() => {
                      setInputValue(item.text)
                    }}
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

          <Card title="使用提示" size="small" className={styles.tipsCard}>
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
        </div>
      </div>
    </div>
  )
}

export default AIAssistant
