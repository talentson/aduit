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
import { useTranslation } from 'react-i18next'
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

function AIAssistant() {
  const { t } = useTranslation()
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'welcome',
      role: 'assistant',
      content: t('aiAssistant.welcomeMessage'),
      timestamp: new Date(),
    },
  ])
  const [inputValue, setInputValue] = useState('')
  const [loading, setLoading] = useState(false)
  const [selectedContext, setSelectedContext] = useState('none')
  const messagesEndRef = useRef<HTMLDivElement>(null)

  const QUICK_QUESTIONS = [
    { icon: <AuditOutlined />, text: t('aiAssistant.qq1'), tag: t('aiAssistant.qq1Tag') },
    { icon: <FileTextOutlined />, text: t('aiAssistant.qq2'), tag: t('aiAssistant.qq2Tag') },
    { icon: <BankOutlined />, text: t('aiAssistant.qq3'), tag: t('aiAssistant.qq3Tag') },
    { icon: <BookOutlined />, text: t('aiAssistant.qq4'), tag: t('aiAssistant.qq4Tag') },
  ]

  const CONTEXT_PRESETS = [
    { value: 'none', label: t('aiAssistant.contextNone') },
    { value: 'audit', label: t('aiAssistant.contextAudit') },
    { value: 'knowledge', label: t('aiAssistant.contextKnowledge') },
    { value: 'document', label: t('aiAssistant.contextDocument') },
    { value: 'bank_flow', label: t('aiAssistant.contextBankFlow') },
  ]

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
        content: response?.content || t('aiAssistant.serviceUnavailable'),
        timestamp: new Date(),
      }
      setMessages((prev) => [...prev, assistantMessage])
    } catch {
      message.error(t('aiAssistant.responseFailed'))
      setMessages((prev) => [
        ...prev,
        {
          id: (Date.now() + 1).toString(),
          role: 'assistant',
          content: t('aiAssistant.serviceUnavailable'),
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
        content: t('aiAssistant.chatCleared'),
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
        title={t('aiAssistant.title')}
        subtitle={t('aiAssistant.subtitle')}
        extra={
          <Button type="text" icon={<ClearOutlined />} onClick={handleClear}>
            {t('aiAssistant.clearChat')}
          </Button>
        }
      />

      <div className={styles.chatLayout}>
        <div className={styles.chatMain}>
          <Card className={styles.chatCard} styles={{ body: { height: '100%', overflow: 'auto', padding: '16px' } }}>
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
                <Text strong>{t('aiAssistant.contextLabel')}</Text>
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
                  placeholder={t('aiAssistant.inputPlaceholder')}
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
                  {t('aiAssistant.sendButton')}
                </Button>
              </Space.Compact>
            </Space>
          </Card>
        </div>

        <div className={styles.chatSidebar}>
          <Card title={<Space><BulbOutlined />{t('aiAssistant.quickQuestions')}</Space>} size="small">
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

          <Card title={t('aiAssistant.tips')} size="small" className={styles.tipsCard}>
            <Space direction="vertical" size="small">
              <Tag color="blue">{t('aiAssistant.tipContext')}</Tag>
              <Text type="secondary" style={{ fontSize: 12 }}>
                {t('aiAssistant.tipContextDesc')}
              </Text>
              <Divider style={{ margin: '8px 0' }} />
              <Tag color="green">{t('aiAssistant.tipSkills')}</Tag>
              <Text type="secondary" style={{ fontSize: 12 }}>
                {t('aiAssistant.tipSkillsDesc')}
              </Text>
              <Divider style={{ margin: '8px 0' }} />
              <Tag color="orange">{t('aiAssistant.tipRegulation')}</Tag>
              <Text type="secondary" style={{ fontSize: 12 }}>
                {t('aiAssistant.tipRegulationDesc')}
              </Text>
            </Space>
          </Card>
        </div>
      </div>
    </div>
  )
}

export default AIAssistant
