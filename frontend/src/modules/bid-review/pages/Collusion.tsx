import { useState, useEffect } from 'react'
import {
  Card,
  Table,
  Button,
  Space,
  Tag,
  message,
  Modal,
  Form,
  Input,
  Alert,
  Row,
  Col,
  Progress,
  Upload,
  Tabs,
  List,
  Typography,
  Divider,
  Badge,
  Image,
  Empty,
  Popconfirm,
} from 'antd'
import type { UploadFile } from 'antd'
import {
  PlusOutlined,
  EyeOutlined,
  DeleteOutlined,
  PlayCircleOutlined,
  UploadOutlined,
  FilePdfOutlined,
  FileWordOutlined,
  FileExcelOutlined,
  FileImageOutlined,
  FileTextOutlined,
  WarningOutlined,
  CheckCircleOutlined,
  LinkOutlined,
} from '@ant-design/icons'
import { bidReviewAPI } from '../../../api'
import { useAuthStore } from '../../../stores/auth'
import { PageHeader, DataTable, StatusTag, PageSkeleton } from '../../../components/common'
import styles from './Collusion.module.css'

const { Text } = Typography

const SEVERITY_COLOR: Record<string, string> = {
  '重大': 'error',
  '重要': 'warning',
  '一般': 'default',
}

const MATCH_TYPE_LABEL: Record<string, { label: string; color: string }> = {
  identical: { label: '完全相同', color: 'error' },
  nearly_identical: { label: '高度雷同', color: 'error' },
  scaled: { label: '缩放雷同', color: 'warning' },
  same_angle: { label: '同角度拍摄', color: 'warning' },
  cropped: { label: '裁剪雷同', color: 'default' },
}

function getFileIcon(filename: string) {
  const ext = filename.toLowerCase().split('.').pop() || ''
  if (['pdf'].includes(ext)) return <FilePdfOutlined style={{ color: '#f5222d', fontSize: 20 }} />
  if (['doc', 'docx'].includes(ext)) return <FileWordOutlined style={{ color: '#1890ff', fontSize: 20 }} />
  if (['xls', 'xlsx'].includes(ext)) return <FileExcelOutlined style={{ color: '#52c41a', fontSize: 20 }} />
  if (['png', 'jpg', 'jpeg', 'bmp', 'tiff', 'tif', 'gif'].includes(ext)) return <FileImageOutlined style={{ color: '#722ed1', fontSize: 20 }} />
  return <FileTextOutlined style={{ color: '#8c8c8c', fontSize: 20 }} />
}

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

interface DocAnalysisResult {
  batch_id: string
  project_name: string
  total_files: number
  parsed_count: number
  error_count: number
  errors: { file: string; error: string }[]
  documents: Array<{
    doc_id: string
    filename: string
    bidder_name: string
    file_type: string
    file_size: number
    images_extracted: number
    text_length: number
    ocr_used: boolean
    parse_success: boolean
    error: string
  }>
  findings_summary: {
    image_match_groups: number
    metadata_issues: number
    text_similarity_groups: number
    price_findings: number
  }
  risk_summary: {
    total_documents: number
    total_images: number
    image_match_groups: number
    metadata_issues: number
    text_similarity_groups: number
    price_findings: number
    total_risk_score: number
    risk_level: string
  }
}

function Collusion() {
  const token = useAuthStore(s => s.token)
  const baseUrl = import.meta.env.VITE_API_BASE_URL || '/api/v1'
  const imgUrl = (imageId: string) =>
    `${baseUrl}/bid-review/documents/image/${imageId}${token ? `?token=${encodeURIComponent(token)}` : ''}`
  const [items, setItems] = useState<any[]>([])
  const [loading, setLoading] = useState(false)
  const [modalOpen, setModalOpen] = useState(false)
  const [form] = Form.useForm()
  const [matrixOpen, setMatrixOpen] = useState(false)
  const [matrixData, _setMatrixData] = useState<any[]>([])

  const [activeTab, setActiveTab] = useState('structured')
  const [uploadProjectName, setUploadProjectName] = useState('')
  const [fileList, setFileList] = useState<UploadFile[]>([])
  const [analyzing, setAnalyzing] = useState(false)
  const [analysisResult, setAnalysisResult] = useState<DocAnalysisResult | null>(null)
  const [detailOpen, setDetailOpen] = useState(false)
  const [detailGroup, setDetailGroup] = useState<any>(null)
  const [previewImage, setPreviewImage] = useState<string>('')
  const [previewOpen, setPreviewOpen] = useState(false)

  // ── 文章5步路径: 全量数据筛查 ──
  const [screeningInput, setScreeningInput] = useState<string>('')
  const [screeningLoading, setScreeningLoading] = useState(false)
  const [screeningResult, setScreeningResult] = useState<any>(null)

  const fetchList = async () => {
    setLoading(true)
    try {
      const response = await bidReviewAPI.collusion.list() as any
      setItems(response.items || response.data?.items || response.data || response || [])
    } catch {
      // silent
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchList()
  }, [])

  const handleDetect = async (projectId: string) => {
    if (!projectId) {
      message.warning('该记录缺少项目编号，无法触发检测')
      return
    }
    try {
      setLoading(true)
      await bidReviewAPI.collusion.runDetection(projectId)
      message.success('已触发串标检测')
      await fetchList()
    } catch (e: any) {
      message.error(`检测失败: ${e?.message || e}`)
    } finally {
      setLoading(false)
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await bidReviewAPI.collusion.delete(id)
      message.success('记录已删除')
      await fetchList()
    } catch (e: any) {
      message.error(`删除失败: ${e?.message || e}`)
    }
  }

  const handleAnalyze = async () => {
    if (fileList.length === 0) {
      message.warning('请先上传投标文件')
      return
    }
    if (!uploadProjectName.trim()) {
      message.warning('请输入项目名称')
      return
    }
    setAnalyzing(true)
    try {
      const formData = new FormData()
      formData.append('project_name', uploadProjectName)
      fileList.forEach(f => {
        if (f.originFileObj) {
          formData.append('files', f.originFileObj as any)
        }
      })
      const token = localStorage.getItem('token') || (window as any).__TOKEN__ || ''
      const resp = await fetch(`${baseUrl}/bid-review/documents/upload`, {
        method: 'POST',
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: formData,
      })
      if (!resp.ok) {
        throw new Error(`上传失败: ${resp.status} ${resp.statusText}`)
      }
      const data = await resp.json()
      if (data.code === 0 || data.code === 200 || data.success) {
        const result = data.data || data
        setAnalysisResult(result)
        const counts = [
          result.risk_summary?.image_match_groups ? `${result.risk_summary.image_match_groups}组图片雷同` : '',
          result.findings_summary?.text_similarity_groups ? `${result.findings_summary.text_similarity_groups}组文本雷同` : '',
          (result.price_findings?.length || 0) > 0 ? `${result.price_findings.length}项报价异常` : '',
        ].filter(Boolean).join('、')
        message.success(`分析完成${counts ? ': ' + counts : ''}`)
      } else {
        message.error(data.message || '分析失败')
      }
    } catch (e: any) {
      message.error(`分析失败: ${e.message}`)
    } finally {
      setAnalyzing(false)
    }
  }

  const handleReset = () => {
    setFileList([])
    setAnalysisResult(null)
    setUploadProjectName('')
  }

  const handleScreen = async () => {
    if (!screeningInput.trim()) {
      message.warning('请输入项目清单 JSON')
      return
    }
    let projects: unknown[]
    try {
      projects = JSON.parse(screeningInput)
      if (!Array.isArray(projects) || projects.length === 0) {
        throw new Error('项目清单应为非空数组')
      }
    } catch (e: any) {
      message.error(`JSON 解析失败: ${e.message}`)
      return
    }
    setScreeningLoading(true)
    try {
      const resp = await bidReviewAPI.screenCrossProject(projects) as any
      const data = resp.data ?? resp
      setScreeningResult(data)
      const s = data.summary || {}
      message.success(`筛查完成: ${s.findings_count || 0}项嫌疑,证据链完整性${Math.round((s.evidence_chain_completeness || 0) * 100)}%`)
    } catch (e: any) {
      message.error(`筛查失败: ${e.message}`)
    } finally {
      setScreeningLoading(false)
    }
  }

  const EVIDENCE_TIER_LABEL: Record<string, { label: string; color: string }> = {
    behavioral_clue: { label: '行为线索', color: 'default' },
    legal_presumption: { label: '法定推定', color: 'warning' },
    complete_chain: { label: '完整证据链', color: 'error' },
  }
  const CLASSIFICATION_LABEL: Record<string, { label: string; color: string }> = {
    suspect: { label: '疑点描述', color: 'default' },
    pending_verification: { label: '待核实取证', color: 'warning' },
    confirmed: { label: '已定性', color: 'error' },
  }
  const EVIDENCE_CHAIN_CATEGORY_LABEL: Record<string, string> = {
    operation_homogenization: '投标操作与文件同质化证据(核心书证)',
    entity_penetration: '供应商主体关联穿透证据',
    fund_flow: '资金往来铁证(最具说服力)',
    procurement_collusion: '采购端串通协同证据',
  }

  const columns = [
    { title: '项目名称', dataIndex: 'project_name', key: 'project_name', ellipsis: true },
    { title: '投标人数量', dataIndex: 'bidder_count', key: 'bidder_count', width: 100 },
    {
      title: '异常数量', key: 'anomaly_count', width: 100,
      render: (_: unknown, record: any) => (
        <Tag color={record.anomaly_count > 0 ? 'error' : 'success'}>{record.anomaly_count || 0}</Tag>
      ),
    },
    {
      title: '相似度', dataIndex: 'similarity_score', key: 'similarity_score', width: 120,
      render: (score: number) => (
        <Progress percent={score || 0} size="small"
          status={score >= 80 ? 'exception' : score >= 60 ? 'normal' : 'success'} />
      ),
    },
    { title: '状态', dataIndex: 'status', key: 'status', width: 100, render: (s: string) => <StatusTag status={s} /> },
    { title: '创建时间', dataIndex: 'created_at', key: 'created_at', width: 160 },
    {
      title: '操作', key: 'action', width: 220,
      render: (_: unknown, record: any) => (
        <Space>
          <Button size="small" icon={<PlayCircleOutlined />} onClick={() => handleDetect(record.project_id)}>检测</Button>
          <Button size="small" icon={<EyeOutlined />} onClick={() => setMatrixOpen(true)}>相似度</Button>
          <Popconfirm title="确认删除该记录?" onConfirm={() => handleDelete(record.id)} okText="删除" cancelText="取消">
            <Button size="small" danger icon={<DeleteOutlined />}>删除</Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  const renderScreeningTab = () => (
    <div>
      {!screeningResult ? (
        <Card>
          <Space direction="vertical" style={{ width: '100%' }} size="middle">
            <Alert
              message="AI智能体全量数据筛查(文章5步审计路径)"
              description={
                <div>
                  <div>第1步: 跨项目4种嫌疑判据(供应商集中/采购工程师固定/投标失败后中标/频率异常)</div>
                  <div>第3步: 陪标高风险画像(行为轨迹异常/报价违背市场规律/采购邀约佐证)</div>
                  <div>第4步: 4类证据完整性评估(同质化/关联穿透/资金往来/采购端串通)</div>
                  <div>第5步: 证据分层与分层次表述(疑点/待核实/已定性)</div>
                  <div style={{ marginTop: 8, color: '#873800' }}>
                    注: AI锁定的异常数据只是疑点,不是定性结论。从疑点到证据需逐项核查闭环验证。
                  </div>
                </div>
              }
              type="info"
              showIcon
            />
            <div>
              <Text strong>项目清单 JSON(含采购工程师/投标人/中标方/母公司/邀约类型等字段):</Text>
              <Input.TextArea
                value={screeningInput}
                onChange={e => setScreeningInput(e.target.value)}
                rows={12}
                placeholder={`[
  {
    "project_name": "采购项目1",
    "purchase_engineer": "张工",
    "bidders": [
      {"company_name":"A公司","is_winner":true,"bid_price":100,"parent_company":"X集团","invitation_type":"directed"},
      {"company_name":"B公司","is_winner":false,"bid_price":200,"parent_company":"Y集团"},
      {"company_name":"C公司","is_winner":false,"bid_price":210}
    ]
  }
]`}
                style={{ fontFamily: 'monospace', fontSize: 12, marginTop: 6 }}
              />
            </div>
            <Space>
              <Button type="primary" size="large" icon={<PlayCircleOutlined />} loading={screeningLoading} onClick={handleScreen}>
                执行全量筛查
              </Button>
              <Button size="large" onClick={() => { setScreeningInput(''); setScreeningResult(null) }}>重置</Button>
            </Space>
          </Space>
        </Card>
      ) : (
        <Space direction="vertical" style={{ width: '100%' }} size="middle">
          {/* 概要卡片 */}
          <Card>
            <Row gutter={16} align="middle">
              <Col flex="auto">
                <Space direction="vertical" size={4}>
                  <Text strong style={{ fontSize: 16 }}>{screeningResult.project_name}</Text>
                  <Text type="secondary">筛查ID: {screeningResult.screening_id}</Text>
                </Space>
              </Col>
              <Col>
                <Tag color={
                  screeningResult.summary?.risk_level === '高风险' ? 'error' :
                  screeningResult.summary?.risk_level === '中风险' ? 'warning' :
                  screeningResult.summary?.risk_level === '低风险' ? 'processing' : 'success'
                } style={{ fontSize: 14, padding: '4px 12px' }}>
                  {screeningResult.summary?.risk_level || '未知'}
                </Tag>
              </Col>
            </Row>
            <Divider style={{ margin: '12px 0' }} />
            <Row gutter={16}>
              <Col span={6}>
                <div style={{ textAlign: 'center' }}>
                  <div style={{ fontSize: 28, fontWeight: 600, color: '#f5222d' }}>{screeningResult.summary?.findings_count || 0}</div>
                  <div style={{ color: '#8c8c8c' }}>嫌疑发现数</div>
                </div>
              </Col>
              <Col span={6}>
                <div style={{ textAlign: 'center' }}>
                  <div style={{ fontSize: 28, fontWeight: 600, color: '#722ed1' }}>{screeningResult.summary?.high_risk_profiles || 0}</div>
                  <div style={{ color: '#8c8c8c' }}>高风险陪标画像</div>
                </div>
              </Col>
              <Col span={6}>
                <div style={{ textAlign: 'center' }}>
                  <div style={{ fontSize: 28, fontWeight: 600, color: screeningResult.summary?.evidence_chain_complete ? '#f5222d' : '#faad14' }}>
                    {Math.round((screeningResult.summary?.evidence_chain_completeness || 0) * 100)}%
                  </div>
                  <div style={{ color: '#8c8c8c' }}>证据链完整性</div>
                </div>
              </Col>
              <Col span={6}>
                <div style={{ textAlign: 'center' }}>
                  <div style={{ fontSize: 28, fontWeight: 600, color: '#1890ff' }}>{screeningResult.summary?.projects_count || 0}</div>
                  <div style={{ color: '#8c8c8c' }}>筛查项目数</div>
                </div>
              </Col>
            </Row>
          </Card>

          {/* 4类证据完整性进度 */}
          {screeningResult.summary_evidence_chain?.categories && (
            <Card title="4类证据完整性评估(文章第4步)">
              <Alert
                message={screeningResult.summary_evidence_chain.is_complete_chain
                  ? '已构成完整证据链(>=3类证据完整性>=30%且资金往来类有命中)'
                  : '证据链尚未闭环,需补充配套证据'}
                type={screeningResult.summary_evidence_chain.is_complete_chain ? 'error' : 'warning'}
                showIcon
                style={{ marginBottom: 12 }}
              />
              <Row gutter={[16, 16]}>
                {Object.entries(screeningResult.summary_evidence_chain.categories).map(([key, cat]: [string, any]) => (
                  <Col span={12} key={key}>
                    <Card size="small" type="inner">
                      <Space direction="vertical" size={4} style={{ width: '100%' }}>
                        <Space>
                          <Tag color={cat.hit_count > 0 ? 'error' : 'default'}>
                            {cat.hit_count} 项命中
                          </Tag>
                          <Text strong style={{ fontSize: 13 }}>{EVIDENCE_CHAIN_CATEGORY_LABEL[key] || key}</Text>
                        </Space>
                        <Progress
                          percent={Math.round(cat.completeness * 100)}
                          size="small"
                          status={cat.completeness >= 0.5 ? 'exception' : cat.completeness >= 0.2 ? 'active' : 'normal'}
                        />
                        <Text type="secondary" style={{ fontSize: 11 }}>
                          命中 {cat.unique_types_hit}/{cat.total_types} 种证据类型
                        </Text>
                      </Space>
                    </Card>
                  </Col>
                ))}
              </Row>
              {screeningResult.summary_evidence_chain.gap_actions?.length > 0 && (
                <div style={{ marginTop: 12 }}>
                  <Text strong>补充取证建议:</Text>
                  <List
                    size="small"
                    dataSource={screeningResult.summary_evidence_chain.gap_actions}
                    renderItem={(a: string, i: number) => (
                      <List.Item style={{ padding: '4px 0' }}>
                        <Text type="secondary" style={{ fontSize: 12 }}>{i + 1}. {a}</Text>
                      </List.Item>
                    )}
                  />
                </div>
              )}
            </Card>
          )}

          {/* 分层次结论 */}
          {screeningResult.findings?.length > 0 && (
            <Card title={`分层次结论(${screeningResult.findings.length} 项)`}>
              {['suspect', 'pending_verification', 'confirmed'].map(cls => {
                const items = screeningResult.findings.filter((f: any) => f.classification === cls)
                if (items.length === 0) return null
                const info = CLASSIFICATION_LABEL[cls]
                if (!info) return null
                return (
                  <div key={cls} style={{ marginBottom: 16 }}>
                    <Space style={{ marginBottom: 8 }}>
                      <Tag color={info.color} icon={<WarningOutlined />}>{info.label}</Tag>
                      <Text type="secondary">{items.length} 项</Text>
                    </Space>
                    <List
                      size="small"
                      dataSource={items}
                      renderItem={(f: any) => (
                        <List.Item>
                          <Space direction="vertical" size={2} style={{ width: '100%' }}>
                            <Space wrap>
                              <Tag color={SEVERITY_COLOR[f.severity]}>{f.severity}</Tag>
                              <Tag color={EVIDENCE_TIER_LABEL[f.evidence_tier]?.color || 'default'}>
                                {EVIDENCE_TIER_LABEL[f.evidence_tier]?.label || f.evidence_tier}
                              </Tag>
                              <Text strong>{f.title}</Text>
                            </Space>
                            <Text type="secondary" style={{ fontSize: 12 }}>{f.description}</Text>
                            {f.follow_up_actions?.length > 0 && (
                              <div style={{ background: '#fff7e6', padding: 6, borderRadius: 4, fontSize: 12 }}>
                                <Text strong style={{ color: '#873800' }}>下一步核查:</Text>
                                {f.follow_up_actions.map((a: string, i: number) => (
                                  <div key={i} style={{ color: '#873800' }}>{i + 1}. {a}</div>
                                ))}
                              </div>
                            )}
                          </Space>
                        </List.Item>
                      )}
                    />
                  </div>
                )
              })}
            </Card>
          )}

          <Space>
            <Button icon={<PlusOutlined />} onClick={() => { setScreeningResult(null); setScreeningInput('') }}>重新筛查</Button>
          </Space>
        </Space>
      )}
    </div>
  )

  const renderDocUploadTab = () => (
    <div>
      {!analysisResult ? (
        <Card>
          <Space direction="vertical" style={{ width: '100%' }} size="large">
            <Alert
              message="批量上传投标文档检测雷同"
              description="支持 PDF、Word(docx)、Excel、图片(png/jpg扫描件)等格式。系统自动提取文本、元数据和内嵌图片，检测跨投标人的图片雷同（同图/缩放/裁剪/同角度拍摄）、元数据泄露（同一作者/设备）、文本雷同。文件名建议以「单位名称_文件名」格式命名以自动识别投标人。"
              type="info"
              showIcon
            />
            <Form layout="inline">
              <Form.Item label="项目名称" required>
                <Input
                  style={{ width: 320 }}
                  placeholder="例如：XX工程招标项目"
                  value={uploadProjectName}
                  onChange={e => setUploadProjectName(e.target.value)}
                />
              </Form.Item>
            </Form>
            <Upload.Dragger
              multiple
              fileList={fileList}
              onChange={({ fileList: fl }) => setFileList(fl)}
              beforeUpload={() => false}
              accept=".pdf,.doc,.docx,.xls,.xlsx,.png,.jpg,.jpeg,.bmp,.tiff,.tif,.txt,.csv"
            >
              <p className="ant-upload-drag-icon"><UploadOutlined style={{ fontSize: 48, color: '#1890ff' }} /></p>
              <p className="ant-upload-text">点击或拖拽文件到此区域上传</p>
              <p className="ant-upload-hint">
                支持 PDF / Word(docx) / Excel / 图片 / 文本，可批量选择多家单位文件
              </p>
            </Upload.Dragger>
            {fileList.length > 0 && (
              <Card size="small" title={`已选择 ${fileList.length} 个文件`} extra={
                <Button size="small" onClick={() => setFileList([])}>清空</Button>
              }>
                <List
                  size="small"
                  dataSource={fileList}
                  renderItem={f => (
                    <List.Item>
                      <Space>
                        {getFileIcon(f.name)}
                        <Text>{f.name}</Text>
                        <Text type="secondary" style={{ fontSize: 12 }}>{formatSize(f.size || 0)}</Text>
                      </Space>
                    </List.Item>
                  )}
                />
              </Card>
            )}
            <Space>
              <Button type="primary" size="large" icon={<PlayCircleOutlined />} loading={analyzing} onClick={handleAnalyze}>
                开始雷同检测
              </Button>
              <Button size="large" onClick={handleReset}>重置</Button>
            </Space>
          </Space>
        </Card>
      ) : (
        <Space direction="vertical" style={{ width: '100%' }} size="middle">
          <Card>
            <Row gutter={16} align="middle">
              <Col flex="auto">
                <Space direction="vertical" size={4}>
                  <Text strong style={{ fontSize: 16 }}>{analysisResult.project_name}</Text>
                  <Text type="secondary">批次ID: {analysisResult.batch_id}</Text>
                </Space>
              </Col>
              <Col>
                <Tag color={
                  analysisResult.risk_summary.risk_level === '高风险' ? 'error' :
                  analysisResult.risk_summary.risk_level === '中风险' ? 'warning' :
                  analysisResult.risk_summary.risk_level === '低风险' ? 'processing' : 'success'
                } style={{ fontSize: 14, padding: '4px 12px' }}>
                  {analysisResult.risk_summary.risk_level}
                </Tag>
              </Col>
            </Row>
            <Divider style={{ margin: '12px 0' }} />
            <Row gutter={16}>
              <Col span={4}>
                <div style={{ textAlign: 'center' }}>
                  <div style={{ fontSize: 28, fontWeight: 600, color: analysisResult.parsed_count > 0 ? '#1890ff' : '#8c8c8c' }}>
                    {analysisResult.parsed_count}
                  </div>
                  <div style={{ color: '#8c8c8c' }}>成功解析文档</div>
                </div>
              </Col>
              <Col span={4}>
                <div style={{ textAlign: 'center' }}>
                  <div style={{ fontSize: 28, fontWeight: 600, color: '#722ed1' }}>{analysisResult.risk_summary.total_images}</div>
                  <div style={{ color: '#8c8c8c' }}>提取图片</div>
                </div>
              </Col>
              <Col span={4}>
                <div style={{ textAlign: 'center' }}>
                  <div style={{ fontSize: 28, fontWeight: 600, color: analysisResult.findings_summary.image_match_groups > 0 ? '#f5222d' : '#52c41a' }}>
                    {analysisResult.findings_summary.image_match_groups}
                  </div>
                  <div style={{ color: '#8c8c8c' }}>图片雷同组</div>
                </div>
              </Col>
              <Col span={4}>
                <div style={{ textAlign: 'center' }}>
                  <div style={{ fontSize: 28, fontWeight: 600, color: analysisResult.findings_summary.metadata_issues > 0 ? '#faad14' : '#52c41a' }}>
                    {analysisResult.findings_summary.metadata_issues}
                  </div>
                  <div style={{ color: '#8c8c8c' }}>元数据问题</div>
                </div>
              </Col>
              <Col span={4}>
                <div style={{ textAlign: 'center' }}>
                  <div style={{ fontSize: 28, fontWeight: 600, color: analysisResult.findings_summary.text_similarity_groups > 0 ? '#fa8c16' : '#52c41a' }}>
                    {analysisResult.findings_summary.text_similarity_groups}
                  </div>
                  <div style={{ color: '#8c8c8c' }}>文本雷同</div>
                </div>
              </Col>
              <Col span={4}>
                <div style={{ textAlign: 'center' }}>
                  <div style={{ fontSize: 28, fontWeight: 600, color: (analysisResult.findings_summary.price_findings || 0) > 0 ? '#f5222d' : '#52c41a' }}>
                    {analysisResult.findings_summary.price_findings || 0}
                  </div>
                  <div style={{ color: '#8c8c8c' }}>报价异常</div>
                </div>
              </Col>
            </Row>
          </Card>

          <Card title={`图片雷同检测结果（${analysisResult.findings_summary.image_match_groups} 组）`}>
            {analysisResult.risk_summary.image_match_groups > 0 ? (
              <List
                dataSource={(analysisResult as any).image_matches || []}
                renderItem={(g: any, idx: number) => {
                  const typeInfo = MATCH_TYPE_LABEL[g.match_type] || { label: g.match_type_label, color: 'default' }
                  return (
                    <List.Item
                      actions={[
                        <Button type="link" icon={<EyeOutlined />} onClick={() => { setDetailGroup(g); setDetailOpen(true) }}>查看详情</Button>
                      ]}
                    >
                      <List.Item.Meta
                        avatar={<Badge count={idx + 1} style={{ backgroundColor: '#1890ff' }} />}
                        title={
                          <Space>
                            <Tag color={SEVERITY_COLOR[g.severity]}><WarningOutlined /> {g.severity}</Tag>
                            <Tag color={typeInfo.color}>{typeInfo.label}</Tag>
                            <Text strong>涉及 {g.bidder_count} 家投标人</Text>
                          </Space>
                        }
                        description={
                          <Space direction="vertical" size={2}>
                            <Text>{g.risk_description}</Text>
                            <Space size={4} wrap>
                              {g.bidders.map((b: string) => (
                                <Tag key={b} color="blue">{b}</Tag>
                              ))}
                            </Space>
                            <Text type="secondary">相似度: {(g.best_similarity * 100).toFixed(1)}%</Text>
                          </Space>
                        }
                      />
                    </List.Item>
                  )
                }}
              />
            ) : (
              <Empty description="未发现跨投标人图片雷同" image={Empty.PRESENTED_IMAGE_SIMPLE} />
            )}
          </Card>

          <Card title={`元数据问题（${analysisResult.findings_summary.metadata_issues} 项）`}>
            {analysisResult.findings_summary.metadata_issues > 0 ? (
              <List
                size="small"
                dataSource={(analysisResult as any).metadata_matches || []}
                renderItem={(m: any) => (
                  <List.Item>
                    <Space>
                      <Tag color={SEVERITY_COLOR[m.severity]}>{m.severity}</Tag>
                      <Text strong>{m.description}</Text>
                      <Space size={4} wrap>
                        {m.bidders?.map((b: string) => <Tag key={b}>{b}</Tag>)}
                      </Space>
                    </Space>
                  </List.Item>
                )}
              />
            ) : (
              <Text type="secondary"><CheckCircleOutlined style={{ color: '#52c41a' }} /> 未发现文档元数据泄露</Text>
            )}
          </Card>

          <Card title={`文本雷同检测（${analysisResult.findings_summary.text_similarity_groups} 组）`}>
            {analysisResult.findings_summary.text_similarity_groups > 0 ? (
              <List
                size="small"
                dataSource={(analysisResult as any).text_similarity_groups || []}
                renderItem={(t: any) => (
                  <List.Item>
                    <List.Item.Meta
                      title={
                        <Space>
                          <Tag color={SEVERITY_COLOR[t.severity]}><WarningOutlined /> {t.severity}</Tag>
                          <Space size={4}>
                            {t.bidders?.map((b: string) => <Tag key={b} color="blue">{b}</Tag>)}
                          </Space>
                        </Space>
                      }
                      description={
                        <Space direction="vertical" size={2}>
                          <Text>{t.description}</Text>
                          <Text type="secondary" style={{ fontSize: 12 }}>
                            N-gram相似度: {((t.ngram_similarity || t.similarity || 0) * 100).toFixed(1)}%
                            {t.longest_common_length ? ` · 最长雷同段落: ${t.longest_common_length}字` : ''}
                          </Text>
                          {t.common_snippets?.length > 0 && (
                            <div style={{ background: '#fff7e6', padding: 8, borderRadius: 4, fontSize: 12, maxHeight: 80, overflow: 'auto' }}>
                              {t.common_snippets.slice(0, 2).map((s: any, i: number) => (
                                <div key={i} style={{ color: '#873800' }}>片段{i+1}（{s.length}字）: {s.snippet}</div>
                              ))}
                            </div>
                          )}
                        </Space>
                      }
                    />
                  </List.Item>
                )}
              />
            ) : (
              <Text type="secondary"><CheckCircleOutlined style={{ color: '#52c41a' }} /> 未发现跨投标人文本雷同</Text>
            )}
          </Card>

          {(analysisResult as any).price_findings?.length > 0 && (
            <Card title={`报价异常检测（${(analysisResult as any).price_findings.length} 项）`}>
              <List
                size="small"
                dataSource={(analysisResult as any).price_findings || []}
                renderItem={(p: any) => (
                  <List.Item>
                    <Space>
                      <Tag color={SEVERITY_COLOR[p.severity]}><WarningOutlined /> {p.severity}</Tag>
                      <Text strong>{p.description}</Text>
                      {p.bidders ? (
                        <Space size={4} wrap>
                          {p.bidders.map((b: string) => <Tag key={b} color="blue">{b}</Tag>)}
                        </Space>
                      ) : p.bidder ? (
                        <Tag color="blue">{p.bidder}</Tag>
                      ) : null}
                    </Space>
                  </List.Item>
                )}
              />
            </Card>
          )}

          <Card title={`文档列表（${analysisResult.documents.length} 份）`}>
            <Table
              size="small"
              dataSource={analysisResult.documents}
              rowKey="doc_id"
              pagination={false}
              columns={[
                { title: '文件名', dataIndex: 'filename', key: 'filename', render: (n: string) => <Space>{getFileIcon(n)}<Text>{n}</Text></Space> },
                { title: '投标人', dataIndex: 'bidder_name', key: 'bidder_name', render: (v: string) => v ? <Tag>{v}</Tag> : <Text type="secondary">未识别</Text> },
                { title: '类型', dataIndex: 'file_type', key: 'file_type', width: 80 },
                { title: '大小', dataIndex: 'file_size', key: 'file_size', width: 90, render: (v: number) => formatSize(v) },
                { title: '图片', dataIndex: 'images_extracted', key: 'images_extracted', width: 70, render: (v: number) => v > 0 ? <Tag color="purple">{v}</Tag> : '-' },
                { title: '文本', dataIndex: 'text_length', key: 'text_length', width: 90, render: (v: number) => v > 0 ? `${(v / 1000).toFixed(1)}k字` : '-' },
                { title: 'OCR', dataIndex: 'ocr_used', key: 'ocr_used', width: 70, render: (v: boolean) => v ? <Tag color="cyan">是</Tag> : '-' },
                {
                  title: '状态', key: 'status', width: 80,
                  render: (_: unknown, r: any) => r.parse_success ? <Tag color="success">成功</Tag> : <Tag color="error">失败</Tag>
                },
              ]}
            />
          </Card>

          <Space>
            <Button icon={<PlusOutlined />} onClick={handleReset}>新一批检测</Button>
          </Space>
        </Space>
      )}
    </div>
  )

  if (loading && items.length === 0) {
    return <PageSkeleton layout="table" headerTitle="串标检测" />
  }

  return (
    <div className={styles.container}>
      <PageHeader
        title="围串标审查"
        subtitle="通过结构化数据分析和文档相似度检测，发现围标串标嫌疑"
      />

      <Tabs activeKey={activeTab} onChange={setActiveTab} items={[
        {
          key: 'structured',
          label: '结构化数据分析',
          children: (
            <div>
              <Row gutter={16} style={{ marginBottom: 16 }}>
                <Col span={6}>
                  <Card size="small"><div style={{ fontSize: 24, fontWeight: 600 }}>{items.reduce((s, i) => s + (i.anomaly_count || 0), 0)}</div><div style={{ color: '#8c8c8c' }}>异常总数</div></Card>
                </Col>
                <Col span={6}>
                  <Card size="small"><div style={{ fontSize: 24, fontWeight: 600 }}>{items.filter(i => i.anomaly_count > 0).length}</div><div style={{ color: '#8c8c8c' }}>异常项目</div></Card>
                </Col>
                <Col span={6}>
                  <Card size="small"><div style={{ fontSize: 24, fontWeight: 600 }}>{items.length}</div><div style={{ color: '#8c8c8c' }}>检测总数</div></Card>
                </Col>
                <Col span={6}>
                  <Card size="small">
                    <Space direction="vertical" size={0}>
                      <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)} block>新建检测</Button>
                    </Space>
                  </Card>
                </Col>
              </Row>
              <DataTable columns={columns} data={items} loading={loading} rowKey="id" />
            </div>
          ),
        },
        {
          key: 'document',
          label: <span><FileImageOutlined /> 文档雷同检测</span>,
          children: renderDocUploadTab(),
        },
        {
          key: 'screening',
          label: <span><PlayCircleOutlined /> 全量数据筛查</span>,
          children: renderScreeningTab(),
        },
      ]} />

      <Modal title="新建串标检测" open={modalOpen} onCancel={() => setModalOpen(false)} onOk={() => form.submit()} width={600}>
        <Form form={form} layout="vertical">
          <Form.Item name="project_name" label="项目名称" rules={[{ required: true }]}><Input placeholder="项目名称" /></Form.Item>
          <Form.Item name="project_id" label="项目编号" rules={[{ required: true }]}><Input placeholder="项目编号" /></Form.Item>
        </Form>
      </Modal>

      <Modal title="相似度矩阵" open={matrixOpen} onCancel={() => setMatrixOpen(false)} footer={null} width={800}>
        {matrixData.length > 0 ? (
          <Table dataSource={matrixData} rowKey="id" pagination={false}
            columns={[
              { title: '投标人A', dataIndex: 'bidder_a' },
              { title: '投标人B', dataIndex: 'bidder_b' },
              { title: '相似度', dataIndex: 'similarity', width: 150,
                render: (sim: number) => <Tag color={sim >= 80 ? 'error' : sim >= 60 ? 'warning' : 'success'}>{sim}%</Tag> },
            ]} />
        ) : (
          <Alert message="暂无相似度数据，请先运行检测" type="info" showIcon />
        )}
      </Modal>

      <Modal
        title={detailGroup ? `${MATCH_TYPE_LABEL[detailGroup.match_type]?.label || detailGroup.match_type_label} - 雷同详情` : '雷同详情'}
        open={detailOpen}
        onCancel={() => setDetailOpen(false)}
        footer={null}
        width={900}
      >
        {detailGroup && (
          <Space direction="vertical" style={{ width: '100%' }} size="middle">
            <Alert
              message={detailGroup.risk_description}
              type={detailGroup.severity === '重大' ? 'error' : detailGroup.severity === '重要' ? 'warning' : 'info'}
              showIcon
            />
            <div>
              <Text strong>涉及投标人：</Text>
              <Space size={4} wrap style={{ marginLeft: 8 }}>
                {detailGroup.bidders.map((b: string) => <Tag key={b} color="blue" icon={<LinkOutlined />}>{b}</Tag>)}
              </Space>
            </div>
            <div>
              <Text strong>相似图片（{detailGroup.images?.length || 0} 张）：</Text>
              <Row gutter={[12, 12]} style={{ marginTop: 8 }}>
                {(detailGroup.images || []).map((img: any) => (
                  <Col span={img.width > img.height ? 12 : 8} key={img.image_id}>
                    <Card
                      size="small"
                      hoverable
                      cover={
                        <div style={{ background: '#f5f5f5', textAlign: 'center', padding: 8, cursor: 'pointer' }}
                             onClick={() => { setPreviewImage(imgUrl(img.image_id)); setPreviewOpen(true) }}>
                          <img
                            src={imgUrl(img.image_id)}
                            alt={img.filename}
                            style={{ maxWidth: '100%', maxHeight: 200, objectFit: 'contain' }}
                          />
                        </div>
                      }
                    >
                      <Card.Meta
                        title={<Text ellipsis style={{ fontSize: 12 }}>{img.filename}</Text>}
                        description={
                          <Space direction="vertical" size={0} style={{ width: '100%' }}>
                            <Tag color="blue" style={{ margin: 0 }}>{img.bidder_name}</Tag>
                            <Text type="secondary" style={{ fontSize: 11 }}>{img.width}x{img.height} · 来自 {img.source_filename}</Text>
                          </Space>
                        }
                      />
                    </Card>
                  </Col>
                ))}
              </Row>
            </div>
          </Space>
        )}
      </Modal>

      <Image
        style={{ display: 'none' }}
        preview={{ visible: previewOpen, src: previewImage, onVisibleChange: setPreviewOpen }}
        src={previewImage}
      />
    </div>
  )
}

export default Collusion
