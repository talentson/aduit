import React, { useState, useRef, useEffect } from 'react';
import { Layout, Input, Button, List, Avatar, Typography, Space, Tag } from 'antd';
import {
  SendOutlined,
  RobotOutlined,
  UserOutlined,
  BulbOutlined,
  CloseOutlined,
} from '@ant-design/icons';

const { Sider } = Layout;
const { Text, Paragraph } = Typography;

interface AIPanelProps {
  visible: boolean;
  onToggle: () => void;
}

interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: Date;
  sources?: string[];
}

const quickQuestions = [
  { text: '如何发现资金挪用问题？', tag: '审计技巧' },
  { text: '审计报告的标准格式是什么？', tag: '文书规范' },
  { text: '银行流水异常有哪些特征？', tag: '银行分析' },
  { text: '哪些法规针对专项资金？', tag: '法规查询' },
];

const AIPanel: React.FC<AIPanelProps> = ({ visible, onToggle }) => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const handleSend = async () => {
    if (!input.trim() || loading) return;

    const userMessage: Message = {
      id: Date.now().toString(),
      role: 'user',
      content: input,
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, userMessage]);
    setInput('');
    setLoading(true);

    setTimeout(() => {
      const assistantMessage: Message = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: `关于"${input}"的问题，我正在分析相关审计知识和法规依据。请稍等...`,
        timestamp: new Date(),
      };
      setMessages((prev) => [...prev, assistantMessage]);
      setLoading(false);
    }, 1000);
  };

  const handleQuickQuestion = (question: string) => {
    setInput(question);
  };

  if (!visible) {
    return (
      <Button
        type="primary"
        icon={<RobotOutlined />}
        onClick={onToggle}
        style={{
          position: 'fixed',
          right: 20,
          bottom: 20,
          borderRadius: 20,
          height: 48,
          boxShadow: '0 4px 12px rgba(0,0,0,0.15)',
        }}
      >
        AI助手
      </Button>
    );
  }

  return (
    <Sider
      width={350}
      theme="light"
      style={{
        height: '100vh',
        position: 'fixed',
        right: 0,
        top: 0,
        bottom: 0,
        borderLeft: '1px solid #f0f0f0',
        display: 'flex',
        flexDirection: 'column',
        zIndex: 100,
      }}
    >
      <div
        style={{
          padding: '16px 20px',
          borderBottom: '1px solid #f0f0f0',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
        }}
      >
        <Space>
          <RobotOutlined style={{ fontSize: 20, color: '#1890ff' }} />
          <Text strong>AI审计助手</Text>
        </Space>
        <Button type="text" icon={<CloseOutlined />} onClick={onToggle} />
      </div>

      {messages.length === 0 && (
        <div style={{ padding: 16 }}>
          <Text type="secondary" style={{ fontSize: 12 }}>
            <BulbOutlined /> 快捷问题
          </Text>
          <div style={{ marginTop: 8 }}>
            {quickQuestions.map((q, index) => (
              <Tag
                key={index}
                style={{
                  marginBottom: 8,
                  cursor: 'pointer',
                  padding: '4px 8px',
                }}
                onClick={() => handleQuickQuestion(q.text)}
              >
                {q.text}
              </Tag>
            ))}
          </div>
        </div>
      )}

      <div
        style={{
          flex: 1,
          overflow: 'auto',
          padding: 16,
        }}
      >
        <List
          dataSource={messages}
          renderItem={(msg) => (
            <div
              style={{
                marginBottom: 16,
                display: 'flex',
                flexDirection: msg.role === 'user' ? 'row-reverse' : 'row',
                alignItems: 'flex-start',
                gap: 8,
              }}
            >
              <Avatar
                icon={msg.role === 'user' ? <UserOutlined /> : <RobotOutlined />}
                style={{
                  backgroundColor: msg.role === 'user' ? '#1890ff' : '#52c41a',
                }}
              />
              <div
                style={{
                  maxWidth: '80%',
                  padding: '8px 12px',
                  borderRadius: 8,
                  backgroundColor: msg.role === 'user' ? '#1890ff' : '#f5f5f5',
                  color: msg.role === 'user' ? '#fff' : 'inherit',
                }}
              >
                <Paragraph
                  style={{
                    margin: 0,
                    color: msg.role === 'user' ? '#fff' : 'inherit',
                  }}
                >
                  {msg.content}
                </Paragraph>
                {msg.sources && msg.sources.length > 0 && (
                  <div style={{ marginTop: 8, fontSize: 12, opacity: 0.8 }}>
                    参考来源: {msg.sources.join(', ')}
                  </div>
                )}
              </div>
            </div>
          )}
        />
        {loading && (
          <div style={{ textAlign: 'center', padding: 16 }}>
            <Text type="secondary">AI正在思考...</Text>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      <div
        style={{
          padding: 16,
          borderTop: '1px solid #f0f0f0',
        }}
      >
        <Input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onPressEnter={handleSend}
          placeholder="输入审计问题..."
          disabled={loading}
          suffix={
            <Button
              type="primary"
              icon={<SendOutlined />}
              onClick={handleSend}
              loading={loading}
              size="small"
            />
          }
        />
      </div>
    </Sider>
  );
};

export default AIPanel;
