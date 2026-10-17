import { useState, useEffect } from 'react'
import {
  Modal,
  Radio,
  Card,
  Space,
  Button,
  Input,
  Spin,
  message,
  Typography,
  Divider,
  Row,
  Col,
  Alert,
} from 'antd'
import {
  FileTextOutlined,
  RobotOutlined,
  ThunderboltOutlined,
  FileWordOutlined,
  ExperimentOutlined,
  FolderOpenOutlined,
  CloudUploadOutlined,
} from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { api, documentAPI } from '../../../api'
import { ROUTES } from '../../../lib/routes'

const { TextArea } = Input
const { Title, Text } = Typography

/** 实施方案模板定义 */
interface PlanTemplate {
  key: string
  title: string
  description: string
  icon: React.ReactNode
}

const PLAN_TEMPLATES: PlanTemplate[] = [
  { key: 'fiscal', title: '财政审计实施方案', description: '适用于财政预算执行、决算审计项目', icon: <FileTextOutlined /> },
  { key: 'economy', title: '经济责任审计实施方案', description: '适用于领导干部经济责任审计', icon: <ExperimentOutlined /> },
  { key: 'investment', title: '固定资产投资审计实施方案', description: '适用于基建、工程项目投资审计', icon: <FolderOpenOutlined /> },
  { key: 'enterprise', title: '企业审计实施方案', description: '适用于国有企业财务收支审计', icon: <FileWordOutlined /> },
  { key: 'general', title: '通用审计实施方案', description: '适用于各类通用审计项目', icon: <FileTextOutlined /> },
]

interface ImplementationPlanModalProps {
  open: boolean
  project?: { id: string; name: string; description?: string }
  onCancel: () => void
}

export default function ImplementationPlanModal({
  open,
  project,
  onCancel,
}: ImplementationPlanModalProps) {
  const navigate = useNavigate()
  const [mode, setMode] = useState<'template' | 'documents'>('template')
  const [selectedTemplate, setSelectedTemplate] = useState<string>('fiscal')
  const [extraRequirements, setExtraRequirements] = useState<string>('')
  const [generating, setGenerating] = useState(false)
  const [generatedContent, setGeneratedContent] = useState<string>('')
  const [templateName, setTemplateName] = useState<string>('')
  const [docCount, setDocCount] = useState<number>(0)
  const [checkingDocs, setCheckingDocs] = useState(false)

  useEffect(() => {
    if (open) {
      setGeneratedContent('')
      setExtraRequirements('')
      setSelectedTemplate('fiscal')
      setMode('template')
      if (project?.id) {
        setCheckingDocs(true)
        documentAPI.listProjectDocuments(project.id)
          .then((res: any) => {
            const items = res?.items || res?.data?.items || (Array.isArray(res) ? res : [])
            setDocCount(Array.isArray(items) ? items.length : 0)
          })
          .catch(() => setDocCount(0))
          .finally(() => setCheckingDocs(false))
      }
    }
  }, [open, project?.id])

  /** 调用后端API生成实施方案 */
  const handleGenerate = async () => {
    if (!project?.id) {
      message.error('项目ID不存在')
      return
    }

    setGenerating(true)
    setGeneratedContent('')

    try {
      const result = await api.post('/projects/plan/generate', {
        project_id: project.id,
        mode,
        template_key: selectedTemplate,
        extra_requirements: extraRequirements,
      })

      const data = (result as any)?.data ?? result
      if (data?.generated && data?.content) {
        setGeneratedContent(data.content)
        setTemplateName(data.template_name || '')
        message.success('审计实施方案生成成功')
      } else {
        message.error(data?.message || '生成失败，请稍后重试')
      }
    } catch (err: any) {
      console.error('[实施方案] 生成失败:', err)
      message.error(err?.message || '生成失败，请稍后重试')
    } finally {
      setGenerating(false)
    }
  }

  /** AI辅助完善当前方案 */
  const handleAIAssist = async () => {
    if (!generatedContent) {
      message.warning('请先生成实施方案')
      return
    }

    setGenerating(true)
    try {
      const aiRes = await (await import('../../../api')).aiAPI.chat({
        message: `请作为审计专家，对以下审计实施方案进行完善和优化，补充遗漏内容，强化可操作性，保持原有结构，直接输出完善后的内容：\n\n${generatedContent}`,
      })
      const improved = (aiRes as any)?.content || (aiRes as any)?.data?.content || ''
      if (improved) {
        setGeneratedContent(improved)
        message.success('AI 已完善方案')
      }
    } catch (err) {
      message.error('AI 辅助完善失败')
    } finally {
      setGenerating(false)
    }
  }

  /** 下载DOCX */
  const handleDownloadDocx = async () => {
    if (!generatedContent) {
      message.warning('请先生成实施方案')
      return
    }

    try {
      const res = await documentAPI.generateDocument({
        template: 'audit_implementation_plan',
        project_id: project?.id,
        variables: {
          project_name: project?.name || '',
          content: generatedContent,
          plan_type: templateName || '审计实施方案',
        },
      })
      const data = (res as any)?.data ?? res
      const docId = data?.id
      if (docId) {
        const baseUrl = import.meta.env.VITE_API_BASE_URL || '/api/v1'
        const link = document.createElement('a')
        link.href = `${baseUrl}/documents/${docId}/download`
        link.download = `审计实施方案-${project?.name || ''}.docx`
        link.click()
        message.success('已开始下载')
      }
    } catch (err) {
      message.error('下载失败')
    }
  }

  return (
    <Modal
      title={
        <Space>
          <ThunderboltOutlined style={{ color: '#722ed1' }} />
          审计实施方案 — AI智能生成
        </Space>
      }
      open={open}
      onCancel={onCancel}
      width={900}
      footer={null}
      destroyOnHidden
      maskClosable={false}
    >
      <Spin spinning={generating} tip={generating ? 'AI正在生成审计实施方案...' : ''}>
        {!generatedContent ? (
          <>
            <Alert
              message="选择生成方式"
              description="您可以选择基于内置模板快速生成，或上传项目资料后由AI深度分析定制方案。"
              type="info"
              showIcon
              style={{ marginBottom: 16 }}
            />

            <Radio.Group
              value={mode}
              onChange={(e) => setMode(e.target.value)}
              style={{ width: '100%', marginBottom: 16 }}
            >
              <Row gutter={16}>
                <Col span={12}>
                  <Card
                    hoverable
                    onClick={() => setMode('template')}
                    style={{
                      borderColor: mode === 'template' ? '#722ed1' : undefined,
                      borderWidth: mode === 'template' ? 2 : 1,
                      cursor: 'pointer',
                    }}
                  >
                    <Card.Meta
                      avatar={<FileTextOutlined style={{ fontSize: 32, color: '#722ed1' }} />}
                      title={
                        <Space>
                          <Radio value="template">模板库模式</Radio>
                        </Space>
                      }
                      description="内置多套专业模板，选择适用类型后AI自动填充细化内容"
                    />
                  </Card>
                </Col>
                <Col span={12}>
                  <Card
                    hoverable
                    onClick={() => setMode('documents')}
                    style={{
                      borderColor: mode === 'documents' ? '#1890ff' : undefined,
                      borderWidth: mode === 'documents' ? 2 : 1,
                      cursor: 'pointer',
                    }}
                  >
                    <Card.Meta
                      avatar={<RobotOutlined style={{ fontSize: 32, color: '#1890ff' }} />}
                      title={
                        <Space>
                          <Radio value="documents">资料分析模式</Radio>
                        </Space>
                      }
                      description="基于您上传的项目资料，AI深度分析后量身定制实施方案"
                    />
                  </Card>
                </Col>
              </Row>
            </Radio.Group>

            {mode === 'template' && (
              <div style={{ marginBottom: 16 }}>
                <Text strong style={{ display: 'block', marginBottom: 8 }}>选择方案模板类型：</Text>
                <Row gutter={[12, 12]}>
                  {PLAN_TEMPLATES.map((tpl) => (
                    <Col span={12} key={tpl.key}>
                      <Card
                        size="small"
                        hoverable
                        onClick={() => setSelectedTemplate(tpl.key)}
                        style={{
                          borderColor: selectedTemplate === tpl.key ? '#722ed1' : undefined,
                          backgroundColor: selectedTemplate === tpl.key ? '#f9f0ff' : undefined,
                          cursor: 'pointer',
                        }}
                      >
                        <Space>
                          <span style={{ fontSize: 18, color: '#722ed1' }}>{tpl.icon}</span>
                          <div>
                            <Text strong>{tpl.title}</Text>
                            <br />
                            <Text type="secondary" style={{ fontSize: 12 }}>{tpl.description}</Text>
                          </div>
                        </Space>
                      </Card>
                    </Col>
                  ))}
                </Row>
              </div>
            )}

            {mode === 'documents' && (
              docCount === 0 && !checkingDocs ? (
                <Alert
                  message="请先上传项目资料"
                  description={
                    <div>
                      <div>当前项目暂无上传的文档资料。AI资料分析模式需要项目文档才能生成定制方案。</div>
                      <Button
                        type="link"
                        icon={<CloudUploadOutlined />}
                        style={{ padding: '4px 0', marginTop: 4 }}
                        onClick={() => {
                          onCancel()
                          navigate(ROUTES.DOCUMENTS)
                        }}
                      >
                        前往文档管理上传资料 →
                      </Button>
                    </div>
                  }
                  type="warning"
                  showIcon
                  style={{ marginBottom: 16 }}
                />
              ) : (
                <Alert
                  message="资料分析模式"
                  description={`AI将分析 ${project?.name || '项目'} 下的 ${docCount > 0 ? docCount + ' 份' : ''} 文档资料（财务报表、凭证、合同、政策文件等），量身定制审计实施方案。`}
                  type="info"
                  showIcon
                  style={{ marginBottom: 16 }}
                />
              )
            )}

            <div style={{ marginBottom: 16 }}>
              <Text strong style={{ display: 'block', marginBottom: 8 }}>额外要求或补充说明（可选）：</Text>
              <TextArea
                rows={3}
                value={extraRequirements}
                onChange={(e) => setExtraRequirements(e.target.value)}
                placeholder="如：重点关注三公经费支出、要包含XX专项审计内容、时间安排在X月前完成等..."
              />
            </div>

            <div style={{ textAlign: 'center', padding: '16px 0' }}>
              <Button
                type="primary"
                size="large"
                icon={<ThunderboltOutlined />}
                onClick={handleGenerate}
                loading={generating}
                disabled={mode === 'documents' && docCount === 0 && !checkingDocs}
                style={{ minWidth: 200 }}
              >
                AI 生成实施方案
              </Button>
            </div>
          </>
        ) : (
          <>
            <Alert
              message={`方案已生成：${templateName}`}
              description="您可以编辑调整内容，使用AI辅助完善，或下载为DOCX文档。"
              type="success"
              showIcon
              style={{ marginBottom: 16 }}
            />

            <div style={{ marginBottom: 16 }}>
              <Title level={5} style={{ marginBottom: 8 }}>方案内容（可编辑）</Title>
              <TextArea
                rows={22}
                value={generatedContent}
                onChange={(e) => setGeneratedContent(e.target.value)}
                style={{ fontFamily: 'SimSun, serif', lineHeight: 1.8 }}
              />
            </div>

            <Divider style={{ margin: '12px 0' }} />

            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <Space>
                <Button icon={<RobotOutlined />} onClick={handleAIAssist} loading={generating}>
                  AI辅助完善
                </Button>
                <Button onClick={() => { setGeneratedContent(''); }}>重新生成</Button>
              </Space>
              <Space>
                <Button onClick={onCancel}>关闭</Button>
                <Button type="primary" icon={<FileWordOutlined />} onClick={handleDownloadDocx}>
                  下载DOCX
                </Button>
              </Space>
            </div>
          </>
        )}
      </Spin>
    </Modal>
  )
}
