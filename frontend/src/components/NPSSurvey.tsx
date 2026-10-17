/**
 * NPS 用户满意度调查组件
 *
 * 功能：
 *  - NPS 评分（0-10分）
 *  - 评分原因文本框（可选）
 *  - 功能模块满意度评分（1-5星）：审计项目管理、知识库、文档处理、AI助手、报告生成
 *  - 改进建议文本框（可选）
 *  - 提交到后端 API：POST /api/v1/survey/nps
 *  - 提交成功后显示感谢信息
 */

import { useState } from 'react'
import { Modal, Rate, Input, Button, Space, Typography, message, Divider } from 'antd'
import { SmileOutlined, MehOutlined, FrownOutlined } from '@ant-design/icons'
import api from '../api/client'

const { Text, Title } = Typography
const { TextArea } = Input

// 功能模块列表
const FEATURE_MODULES = [
  { key: 'audit_project', label: '审计项目管理' },
  { key: 'knowledge', label: '知识库' },
  { key: 'document', label: '文档处理' },
  { key: 'ai_assistant', label: 'AI助手' },
  { key: 'report', label: '报告生成' },
] as const

type FeatureKey = typeof FEATURE_MODULES[number]['key']

export interface NPSSurveyProps {
  visible: boolean
  onClose: () => void
  onSuccess?: () => void
}

interface SurveyData {
  nps_score: number | null
  nps_reason: string
  feature_ratings: Record<FeatureKey, number>
  improvement_suggestions: string
}

// NPS 分数标签
function getNPSLabel(score: number | null): string {
  if (score === null) return '请选择'
  if (score <= 6) return '不太满意'
  if (score <= 8) return '比较满意'
  return '非常满意'
}

function getNPSColor(score: number | null): string {
  if (score === null) return '#8c8c8c'
  if (score <= 6) return '#ff4d4f'
  if (score <= 8) return '#faad14'
  return '#52c41a'
}

function getNPSIcon(score: number | null) {
  if (score === null) return <MehOutlined />
  if (score <= 6) return <FrownOutlined />
  if (score <= 8) return <SmileOutlined />
  return <SmileOutlined />
}

export function NPSSurvey({ visible, onClose, onSuccess }: NPSSurveyProps) {
  const [submitting, setSubmitting] = useState(false)
  const [submitted, setSubmitted] = useState(false)
  const [surveyData, setSurveyData] = useState<SurveyData>({
    nps_score: null,
    nps_reason: '',
    feature_ratings: {
      audit_project: 0,
      knowledge: 0,
      document: 0,
      ai_assistant: 0,
      report: 0,
    },
    improvement_suggestions: '',
  })

  const handleNPSSelect = (score: number) => {
    setSurveyData((prev) => ({ ...prev, nps_score: score }))
  }

  const handleFeatureRate = (key: FeatureKey, value: number) => {
    setSurveyData((prev) => ({
      ...prev,
      feature_ratings: { ...prev.feature_ratings, [key]: value },
    }))
  }

  const handleSubmit = async () => {
    if (surveyData.nps_score === null) {
      message.warning('请先进行 NPS 评分')
      return
    }

    setSubmitting(true)
    try {
      await api.post('/survey/nps', {
        nps_score: surveyData.nps_score,
        nps_reason: surveyData.nps_reason || undefined,
        feature_ratings: surveyData.feature_ratings,
        improvement_suggestions: surveyData.improvement_suggestions || undefined,
      })

      setSubmitted(true)
      message.success('感谢您的反馈！')
      onSuccess?.()

      // 3秒后自动关闭
      setTimeout(() => {
        handleClose()
      }, 3000)
    } catch (error) {
      const msg = error instanceof Error ? error.message : '提交失败，请稍后重试'
      message.error(msg)
    } finally {
      setSubmitting(false)
    }
  }

  const handleClose = () => {
    // 重置状态
    setSubmitted(false)
    setSurveyData({
      nps_score: null,
      nps_reason: '',
      feature_ratings: {
        audit_project: 0,
        knowledge: 0,
        document: 0,
        ai_assistant: 0,
        report: 0,
      },
      improvement_suggestions: '',
    })
    onClose()
  }

  return (
    <Modal
      title="用户满意度调查"
      open={visible}
      onCancel={handleClose}
      width={640}
      footer={null}
      destroyOnHidden
      aria-label="用户满意度调查"
    >
      {submitted ? (
        <div style={{ textAlign: 'center', padding: '40px 0' }} role="status" aria-live="polite">
          <SmileOutlined style={{ fontSize: 64, color: '#52c41a', marginBottom: 16 }} />
          <Title level={4}>感谢您的反馈！</Title>
          <Text type="secondary">您的意见对我们非常重要，我们会持续改进产品体验。</Text>
        </div>
      ) : (
        <div role="form" aria-label="满意度调查表单">
          {/* NPS 评分 */}
          <div style={{ marginBottom: 24 }}>
            <Title level={5} style={{ marginBottom: 12 }}>
              您向同事推荐本系统的可能性有多大？ <span style={{ color: '#ff4d4f' }}>*</span>
            </Title>
            <div
              style={{
                display: 'flex',
                gap: 8,
                flexWrap: 'wrap',
                justifyContent: 'center',
              }}
              role="radiogroup"
              aria-label="NPS 评分 0-10"
            >
              {Array.from({ length: 11 }, (_, i) => i).map((score) => (
                <Button
                  key={score}
                  type={surveyData.nps_score === score ? 'primary' : 'default'}
                  size="large"
                  onClick={() => handleNPSSelect(score)}
                  aria-pressed={surveyData.nps_score === score}
                  aria-label={`${score} 分`}
                  style={{
                    minWidth: 48,
                    fontWeight: surveyData.nps_score === score ? 600 : 400,
                  }}
                >
                  {score}
                </Button>
              ))}
            </div>
            <div
              style={{
                textAlign: 'center',
                marginTop: 8,
                color: getNPSColor(surveyData.nps_score),
                fontSize: 14,
              }}
              aria-live="polite"
            >
              {getNPSIcon(surveyData.nps_score)} {getNPSLabel(surveyData.nps_score)}
            </div>
          </div>

          {/* 评分原因 */}
          <div style={{ marginBottom: 24 }}>
            <Title level={5} style={{ marginBottom: 8 }}>
              请说明您的评分原因（可选）
            </Title>
            <TextArea
              rows={3}
              value={surveyData.nps_reason}
              onChange={(e) =>
                setSurveyData((prev) => ({ ...prev, nps_reason: e.target.value }))
              }
              placeholder="请分享您的使用体验..."
              maxLength={500}
              showCount
              aria-label="评分原因"
            />
          </div>

          <Divider />

          {/* 功能模块满意度 */}
          <div style={{ marginBottom: 24 }}>
            <Title level={5} style={{ marginBottom: 12 }}>
              各功能模块满意度（1-5星）
            </Title>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              {FEATURE_MODULES.map((module) => (
                <div
                  key={module.key}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    padding: '8px 12px',
                    background: '#fafafa',
                    borderRadius: 6,
                  }}
                >
                  <Text>{module.label}</Text>
                  <Rate
                    value={surveyData.feature_ratings[module.key]}
                    onChange={(value) => handleFeatureRate(module.key, value)}
                    aria-label={`${module.label} 满意度评分`}
                  />
                </div>
              ))}
            </div>
          </div>

          {/* 改进建议 */}
          <div style={{ marginBottom: 24 }}>
            <Title level={5} style={{ marginBottom: 8 }}>
              改进建议（可选）
            </Title>
            <TextArea
              rows={3}
              value={surveyData.improvement_suggestions}
              onChange={(e) =>
                setSurveyData((prev) => ({
                  ...prev,
                  improvement_suggestions: e.target.value,
                }))
              }
              placeholder="您希望我们增加哪些功能或改进哪些地方？"
              maxLength={1000}
              showCount
              aria-label="改进建议"
            />
          </div>

          {/* 提交按钮 */}
          <div style={{ textAlign: 'right' }}>
            <Space>
              <Button onClick={handleClose} disabled={submitting}>
                取消
              </Button>
              <Button
                type="primary"
                onClick={handleSubmit}
                loading={submitting}
                disabled={surveyData.nps_score === null}
              >
                提交反馈
              </Button>
            </Space>
          </div>
        </div>
      )}
    </Modal>
  )
}

export default NPSSurvey
