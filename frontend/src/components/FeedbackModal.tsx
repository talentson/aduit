import { useState, useEffect } from 'react'
import { Modal, Form, Select, Rate, Input, Button, message, Space, Typography } from 'antd'
import api from '../api/client'

const { TextArea } = Input
const { Text } = Typography

interface FeedbackModalProps {
  open: boolean
  onClose: () => void
}

interface FeedbackFormData {
  type: 'bug' | 'feature' | 'improvement' | 'other'
  rating?: number
  content: string
  pageUrl: string
  contact?: string
}

const feedbackTypeOptions = [
  { label: '问题报告', value: 'bug' },
  { label: '功能建议', value: 'feature' },
  { label: '改进建议', value: 'improvement' },
  { label: '其他', value: 'other' },
]

/**
 * 反馈表单弹窗
 * 收集用户反馈并提交到后端 API
 */
export default function FeedbackModal({ open, onClose }: FeedbackModalProps) {
  const [form] = Form.useForm<FeedbackFormData>()
  const [submitting, setSubmitting] = useState(false)
  const [submitted, setSubmitted] = useState(false)

  // 自动获取当前页面 URL
  useEffect(() => {
    if (open) {
      form.setFieldsValue({
        pageUrl: window.location.href,
      })
    }
  }, [open, form])

  // 重置表单
  const resetForm = () => {
    form.resetFields()
    setSubmitted(false)
  }

  // 关闭弹窗
  const handleClose = () => {
    if (!submitting) {
      resetForm()
      onClose()
    }
  }

  // 提交反馈
  const handleSubmit = async (values: FeedbackFormData) => {
    setSubmitting(true)
    try {
      await api.post('/feedback', values)
      setSubmitted(true)
      message.success('感谢您的反馈！')
      
      // 2秒后自动关闭
      setTimeout(() => {
        resetForm()
        onClose()
      }, 2000)
    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : '提交失败，请稍后重试'
      message.error(errorMessage)
    } finally {
      setSubmitting(false)
    }
  }

  // 提交成功后的感谢界面
  if (submitted) {
    return (
      <Modal
        open={open}
        onCancel={handleClose}
        footer={null}
        title="感谢您的反馈"
        centered
        width={480}
      >
        <div style={{ textAlign: 'center', padding: '24px 0' }}>
          <div style={{ fontSize: 48, marginBottom: 16 }}>✓</div>
          <Text type="secondary">
            我们已收到您的反馈，会认真考虑并持续改进产品。
          </Text>
        </div>
      </Modal>
    )
  }

  return (
    <Modal
      open={open}
      onCancel={handleClose}
      title="意见反馈"
      footer={null}
      centered
      width={520}
      destroyOnHidden
    >
      <Form
        form={form}
        layout="vertical"
        onFinish={handleSubmit}
        autoComplete="off"
        requiredMark={false}
      >
        {/* 反馈类型 */}
        <Form.Item
          name="type"
          label="反馈类型"
          rules={[{ required: true, message: '请选择反馈类型' }]}
        >
          <Select
            options={feedbackTypeOptions}
            placeholder="请选择反馈类型"
            aria-label="反馈类型"
          />
        </Form.Item>

        {/* 星级评分 */}
        <Form.Item
          name="rating"
          label="评分（可选）"
        >
          <Rate
            tooltips={['非常不满意', '不满意', '一般', '满意', '非常满意']}
            aria-label="满意度评分"
          />
        </Form.Item>

        {/* 反馈内容 */}
        <Form.Item
          name="content"
          label="反馈内容"
          rules={[
            { required: true, message: '请输入反馈内容' },
            { min: 10, message: '反馈内容至少需要10个字符' },
          ]}
          extra="请详细描述您的问题或建议，帮助我们更好地理解"
        >
          <TextArea
            rows={4}
            placeholder="请描述您的问题或建议..."
            maxLength={1000}
            showCount
            aria-label="反馈内容"
          />
        </Form.Item>

        {/* 页面URL（自动填充） */}
        <Form.Item
          name="pageUrl"
          label="当前页面"
          hidden
        >
          <Input readOnly aria-label="当前页面URL" />
        </Form.Item>

        {/* 联系方式 */}
        <Form.Item
          name="contact"
          label="联系方式（可选）"
          rules={[
            { type: 'email', message: '请输入有效的邮箱地址' },
          ]}
          extra="如需我们回复您的反馈，请留下邮箱或电话"
        >
          <Input
            placeholder="邮箱或电话"
            maxLength={100}
            aria-label="联系方式"
          />
        </Form.Item>

        {/* 操作按钮 */}
        <Form.Item style={{ marginBottom: 0, marginTop: 24 }}>
          <Space style={{ width: '100%', justifyContent: 'flex-end' }}>
            <Button onClick={handleClose} disabled={submitting}>
              取消
            </Button>
            <Button
              type="primary"
              htmlType="submit"
              loading={submitting}
            >
              提交反馈
            </Button>
          </Space>
        </Form.Item>
      </Form>
    </Modal>
  )
}
