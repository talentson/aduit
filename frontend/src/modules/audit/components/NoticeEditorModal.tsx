import { useState, useEffect } from 'react'
import { Modal, Form, Input, Button, Space, message, Spin, Divider, Alert } from 'antd'
import { RobotOutlined, FileWordOutlined, ThunderboltOutlined } from '@ant-design/icons'
import { documentAPI, aiAPI } from '../../../api'

/** 通知书编辑弹窗 Props */
interface NoticeEditorModalProps {
  open: boolean
  project?: { id: string; name: string; description?: string }
  onCancel: () => void
}

/** 标准审计通知书模板正文 */
const DEFAULT_CONTENT = `根据《中华人民共和国审计法》的规定和年度审计工作计划安排，决定派出审计组，对你单位进行审计。请予以积极配合，并提供必要的工作条件和有关资料。

一、审计范围
二、审计内容
三、审计组成员
四、审计时间安排
五、需要提供的资料
六、其他事项`

export default function NoticeEditorModal({ open, project, onCancel }: NoticeEditorModalProps) {
  const [form] = Form.useForm()
  const [generating, setGenerating] = useState(false)
  const [aiLoading, setAiLoading] = useState(false)
  const [autoFilled, setAutoFilled] = useState(false)

  useEffect(() => {
    if (open && project) {
      form.resetFields()
      form.setFieldsValue({
        project_name: project.name || '',
        audited_unit: project.name || '',
        audit_period: new Date().getFullYear() + '年度',
        audit_team: '',
        team_leader: '',
        content: DEFAULT_CONTENT,
      })
      setAutoFilled(false)
    }
  }, [open, project, form])

  /** AI 自动生成完整通知书 */
  const handleAIGenerate = async () => {
    const projectName = project?.name || ''
    const projectDesc = project?.description || ''
    const auditedUnit = form.getFieldValue('audited_unit') || projectName
    const auditPeriod = form.getFieldValue('audit_period') || new Date().getFullYear() + '年度'

    setAiLoading(true)
    try {
      const prompt = `请生成一份规范、完整的审计通知书正文。

信息如下：
- 项目名称：${projectName}
- 被审计单位：${auditedUnit}
- 审计期间：${auditPeriod}
- 项目描述：${projectDesc || '无'}

要求：
1. 严格符合《中华人民共和国审计法》规定的审计通知书格式
2. 包含：审计依据、审计范围、审计内容、审计组成员、审计时间安排、需提供资料、审计纪律要求等部分
3. 用语正式、专业，符合审计机关公文规范
4. 直接输出正文内容，不要任何解释说明`

      const res = await aiAPI.chat({ message: prompt })
      const generated = (res as any)?.content || (res as any)?.data?.content || ''
      if (generated) {
        form.setFieldValue('content', generated)
        message.success('AI 已自动生成审计通知书')
        setAutoFilled(true)
      } else {
        message.warning('AI 未返回有效内容，请重试')
      }
    } catch (err) {
      console.error('[通知书编辑] AI生成失败:', err)
      message.error('AI 生成失败，请稍后重试')
    } finally {
      setAiLoading(false)
    }
  }

  /** AI 辅助完善正文 */
  const handleAIAssist = async () => {
    const auditedUnit = form.getFieldValue('audited_unit') || ''
    const auditPeriod = form.getFieldValue('audit_period') || ''
    const auditTeam = form.getFieldValue('audit_team') || ''
    const teamLeader = form.getFieldValue('team_leader') || ''
    const currentContent = form.getFieldValue('content') || ''

    setAiLoading(true)
    try {
      const prompt = `请根据以下信息完善审计通知书正文内容，要求格式规范、用语正式，符合审计法相关规定：
被审计单位：${auditedUnit}
审计期间：${auditPeriod}
审计组名称：${auditTeam}
组长姓名：${teamLeader}
当前正文：
${currentContent || DEFAULT_CONTENT}

请直接输出完善后的正文内容，不要附加说明。`

      const res = await aiAPI.chat({ message: prompt })
      const improved = (res as any)?.content || (res as any)?.data?.content || ''
      if (improved) {
        form.setFieldValue('content', improved)
        message.success('AI 辅助完善完成')
      } else {
        message.warning('AI 未返回有效内容，请重试')
      }
    } catch (err) {
      console.error('[通知书编辑] AI辅助失败:', err)
      message.error('AI 辅助完善失败，请稍后重试')
    } finally {
      setAiLoading(false)
    }
  }

  /** 生成 DOCX */
  const handleGenerate = async () => {
    try {
      const values = await form.validateFields()
      setGenerating(true)

      const res = await documentAPI.generateDocument({
        template: 'audit_notice',
        project_id: project?.id,
        variables: {
          project_name: project?.name || '',
          audited_unit: values.audited_unit || '',
          audit_period: values.audit_period || '',
          audit_team: values.audit_team || '',
          team_leader: values.team_leader || '',
          content: values.content || '',
        },
      })

      const result = (res as any)?.data ?? res
      const docId = result?.id
      const docName = result?.filename || result?.name || '审计通知书.docx'

      if (docId) {
        const baseUrl = import.meta.env.VITE_API_BASE_URL || '/api/v1'
        const downloadUrl = `${baseUrl}/documents/${docId}/download`
        const link = document.createElement('a')
        link.href = downloadUrl
        link.download = docName
        link.click()
        message.success('审计通知书生成成功，已开始下载')
      } else {
        message.success('审计通知书生成成功')
      }
      onCancel()
    } catch (err: any) {
      if (err?.errorFields) return
      console.error('[通知书编辑] 生成失败:', err)
      message.error(err?.message || '生成审计通知书失败')
    } finally {
      setGenerating(false)
    }
  }

  return (
    <Modal
      title={
        <Space>
          <ThunderboltOutlined style={{ color: '#1890ff' }} />
          审计通知书 — AI智能编辑
        </Space>
      }
      open={open}
      onCancel={onCancel}
      width={800}
      footer={null}
      destroyOnHidden
      maskClosable={false}
    >
      {!autoFilled && !aiLoading && (
        <Alert
          message="提示"
          description="点击「AI一键生成」可自动生成完整规范的审计通知书，您也可以手动填写后使用「AI辅助完善」。"
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
        />
      )}

      <Spin spinning={aiLoading} tip={aiLoading ? 'AI正在生成审计通知书...' : ''}>
        <Form
          form={form}
          layout="vertical"
          initialValues={{
            project_name: project?.name || '',
            audited_unit: '',
            audit_period: '',
            audit_team: '',
            team_leader: '',
            content: DEFAULT_CONTENT,
          }}
        >
          <Form.Item label="项目名称" name="project_name">
            <Input readOnly style={{ background: '#f5f5f5', color: 'rgba(0,0,0,0.85)' }} />
          </Form.Item>

          <div style={{ display: 'flex', gap: 16 }}>
            <Form.Item
              label="被审计单位"
              name="audited_unit"
              rules={[{ required: true, message: '请输入被审计单位' }]}
              style={{ flex: 1 }}
            >
              <Input placeholder="请输入被审计单位名称" />
            </Form.Item>

            <Form.Item
              label="审计期间"
              name="audit_period"
              rules={[{ required: true, message: '请输入审计期间' }]}
              style={{ flex: 1 }}
            >
              <Input placeholder="如：2024年度" />
            </Form.Item>
          </div>

          <div style={{ display: 'flex', gap: 16 }}>
            <Form.Item label="审计组名称" name="audit_team" style={{ flex: 1 }}>
              <Input placeholder="请输入审计组名称" />
            </Form.Item>

            <Form.Item label="组长姓名" name="team_leader" style={{ flex: 1 }}>
              <Input placeholder="请输入组长姓名" />
            </Form.Item>
          </div>

          <Divider style={{ margin: '8px 0 16px' }} />

          <Form.Item
            label={
              <Space>
                <span>通知内容正文</span>
                <Button size="small" type="primary" icon={<ThunderboltOutlined />} onClick={handleAIGenerate} loading={aiLoading}>
                  AI一键生成
                </Button>
              </Space>
            }
            name="content"
            rules={[{ required: true, message: '请输入通知内容正文' }]}
          >
            <Input.TextArea rows={14} placeholder="请输入审计通知书正文内容，或点击AI一键生成" />
          </Form.Item>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 8 }}>
            <Space>
              <Button icon={<RobotOutlined />} onClick={handleAIAssist} loading={aiLoading}>
                AI辅助完善
              </Button>
            </Space>
            <Space>
              <Button onClick={onCancel}>稍后再填</Button>
              <Button
                type="primary"
                icon={<FileWordOutlined />}
                loading={generating}
                onClick={handleGenerate}
              >
                生成并下载DOCX
              </Button>
            </Space>
          </div>
        </Form>
      </Spin>
    </Modal>
  )
}
