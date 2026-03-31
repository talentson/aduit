import React, { useState, useEffect } from 'react'
import { Card, Select, Form, Input, Button, Space, Typography, Spin, Alert } from 'antd'
import { FileTextOutlined, CheckCircleOutlined } from '@ant-design/icons'
import axios from 'axios'

const { Title, Text } = Typography
const { Option } = Select
const { TextArea } = Input

interface Template {
  id: string
  name: string
  doc_type: string
  description: string
  variables: Array<{
    name: string
    description: string
    required: boolean
    default_value: string
  }>
}

interface TemplateSelectorProps {
  onTemplateSelect?: (templateId: string) => void
  onRender?: (content: string) => void
}

const TemplateSelector: React.FC<TemplateSelectorProps> = ({
  onTemplateSelect,
  onRender,
}) => {
  const [templates, setTemplates] = useState<Template[]>([])
  const [selectedTemplate, setSelectedTemplate] = useState<Template | null>(null)
  const [loading, setLoading] = useState(false)
  const [rendering, setRendering] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [form] = Form.useForm()

  useEffect(() => {
    loadTemplates()
  }, [])

  const loadTemplates = async () => {
    setLoading(true)
    setError(null)
    try {
      const response = await axios.get('/api/v1/documents/templates')
      if (response.data.success) {
        setTemplates(response.data.templates)
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || '加载模板失败')
    } finally {
      setLoading(false)
    }
  }

  const handleTemplateChange = (templateId: string) => {
    const template = templates.find(t => t.id === templateId)
    setSelectedTemplate(template || null)
    form.resetFields()
    if (onTemplateSelect) {
      onTemplateSelect(templateId)
    }
  }

  const handleRender = async (values: any) => {
    if (!selectedTemplate) return

    setRendering(true)
    setError(null)
    try {
      const response = await axios.post('/api/v1/documents/render', {
        template_id: selectedTemplate.id,
        variables: values,
      })

      if (response.data.success && onRender) {
        onRender(response.data.content)
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || '渲染失败')
    } finally {
      setRendering(false)
    }
  }

  if (loading) {
    return (
      <Card>
        <div style={{ textAlign: 'center', padding: 48 }}>
          <Spin size="large" tip="加载模板..." />
        </div>
      </Card>
    )
  }

  return (
    <Card
      title={
        <Space>
          <FileTextOutlined />
          <span>选择文档模板</span>
        </Space>
      }
    >
      {error && (
        <Alert
          message={error}
          type="error"
          showIcon
          closable
          onClose={() => setError(null)}
          style={{ marginBottom: 16 }}
        />
      )}

      <Form layout="vertical">
        <Form.Item label="模板类型" required>
          <Select
            placeholder="请选择模板"
            onChange={handleTemplateChange}
            value={selectedTemplate?.id}
          >
            {templates.map(template => (
              <Option key={template.id} value={template.id}>
                <Space>
                  <FileTextOutlined />
                  <span>{template.name}</span>
                  <Text type="secondary">({template.doc_type})</Text>
                </Space>
              </Option>
            ))}
          </Select>
        </Form.Item>

        {selectedTemplate && (
          <>
            <Alert
              message={selectedTemplate.description}
              type="info"
              showIcon
              style={{ marginBottom: 16 }}
            />

            <Title level={5}>填写模板变量</Title>
            <Form
              form={form}
              layout="vertical"
              onFinish={handleRender}
            >
              {selectedTemplate.variables.map(variable => (
                <Form.Item
                  key={variable.name}
                  name={variable.name}
                  label={variable.description}
                  required={variable.required}
                  rules={
                    variable.required
                      ? [{ required: true, message: `请填写${variable.description}` }]
                      : undefined
                  }
                >
                  {variable.description.includes('内容') ||
                   variable.description.includes('描述') ||
                   variable.description.includes('意见') ? (
                    <TextArea rows={3} placeholder={variable.default_value || `请输入${variable.description}`} />
                  ) : (
                    <Input placeholder={variable.default_value || `请输入${variable.description}`} />
                  )}
                </Form.Item>
              ))}

              <Form.Item>
                <Button
                  type="primary"
                  htmlType="submit"
                  loading={rendering}
                  icon={<CheckCircleOutlined />}
                >
                  渲染模板
                </Button>
              </Form.Item>
            </Form>
          </>
        )}
      </Form>
    </Card>
  )
}

export default TemplateSelector
