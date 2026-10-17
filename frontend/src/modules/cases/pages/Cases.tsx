import { useState, useEffect, useCallback } from 'react'
import {
  Card,
  Table,
  Tag,
  Input,
  Select,
  Space,
  Button,
  Modal,
  Descriptions,
  Statistic,
  Row,
  Col,
  Spin,
  List,
  message,
  Divider,
} from 'antd'
import { SearchOutlined, ReloadOutlined, FileTextOutlined } from '@ant-design/icons'
import { casesAPI, type CaseItem } from '../../../api/cases'
import { PageHeader } from '../../../components/common'

const DOMAIN_OPTIONS = [
  { value: '工程审计', label: '工程审计' },
  { value: '政府采购', label: '政府采购' },
  { value: '财务审计', label: '财务审计' },
  { value: '合同管理', label: '合同管理' },
  { value: '合规审计', label: '合规审计' },
  { value: '投资审计', label: '投资审计' },
  { value: '绩效审计', label: '绩效审计' },
]

const domainTagColors: Record<string, string> = {
  '工程审计': 'cyan',
  '政府采购': 'purple',
  '财务审计': 'blue',
  '合同管理': 'magenta',
  '合规审计': 'gold',
  '投资审计': 'geekblue',
  '绩效审计': 'green',
}

const severityColors: Record<string, string> = {
  high: '#f5222d',
  medium: '#fa8c16',
  low: '#52c41a',
}

const severityLabels: Record<string, string> = {
  high: '高',
  medium: '中',
  low: '低',
}

const SEVERITY_OPTIONS = [
  { value: 'high', label: '高' },
  { value: 'medium', label: '中' },
  { value: 'low', label: '低' },
]

export default function Cases() {
  const [loading, setLoading] = useState(true)
  const [cases, setCases] = useState<CaseItem[]>([])
  const [stats, setStats] = useState({ total: 0, high_severity_count: 0, total_amount: 0 })
  const [keyword, setKeyword] = useState('')
  const [domainFilter, setDomainFilter] = useState<string | undefined>()
  const [severityFilter, setSeverityFilter] = useState<string | undefined>()
  const [selectedCase, setSelectedCase] = useState<CaseItem | null>(null)
  const [detailModalVisible, setDetailModalVisible] = useState(false)
  const [remediationLoading, setRemediationLoading] = useState(false)
  const [remediationResult, setRemediationResult] = useState<any>(null)
  const [remediationModalVisible, setRemediationModalVisible] = useState(false)

  const fetchCases = useCallback(async () => {
    setLoading(true)
    try {
      const data = await casesAPI.list({
        q: keyword || undefined,
        domain: domainFilter,
        severity: severityFilter,
      })
      setCases(data.results || [])
    } catch (err) {
      console.error('[Cases] 加载案例失败:', err)
      message.error('加载案例库失败，请稍后重试')
    } finally {
      setLoading(false)
    }
  }, [keyword, domainFilter, severityFilter])

  const fetchStats = useCallback(async () => {
    try {
      const data = await casesAPI.getStats() as any
      setStats({
        total: data.total || 0,
        high_severity_count: data.high_severity_count || (data.by_severity?.high || 0),
        total_amount: data.total_amount || 0,
      })
    } catch (err) {
      console.error('[Cases] 加载统计失败:', err)
    }
  }, [])

  useEffect(() => {
    fetchCases()
    fetchStats()
  }, [fetchCases, fetchStats])

  const handleSearch = useCallback(() => {
    fetchCases()
  }, [fetchCases])

  const handleReset = useCallback(() => {
    setKeyword('')
    setDomainFilter(undefined)
    setSeverityFilter(undefined)
  }, [])

  const handleRowClick = useCallback((record: CaseItem) => {
    setSelectedCase(record)
    setDetailModalVisible(true)
  }, [])

  const handleGenerateRemediation = useCallback(async () => {
    if (!selectedCase) return
    setRemediationLoading(true)
    try {
      const data = await casesAPI.getRemediation(selectedCase.case_id)
      setRemediationResult(data)
      setRemediationModalVisible(true)
      message.success('整改建议生成成功')
    } catch (err) {
      console.error('[Cases] 生成整改建议失败:', err)
      message.error('生成整改建议失败，请稍后重试')
    } finally {
      setRemediationLoading(false)
    }
  }, [selectedCase])

  const formatAmount = (amount: number) => amount ? `¥${amount.toLocaleString()}` : '-'

  const columns = [
    {
      title: '案例标题',
      dataIndex: 'title',
      key: 'title',
      ellipsis: true,
      width: 280,
    },
    {
      title: '领域',
      dataIndex: 'domain',
      key: 'domain',
      width: 110,
      render: (domain: string) => (
        <Tag color={domainTagColors[domain] || 'default'}>{domain}</Tag>
      ),
    },
    {
      title: '严重度',
      dataIndex: 'severity',
      key: 'severity',
      width: 90,
      render: (severity: string) => (
        <Tag color={severityColors[severity] || 'default'}>
          {severityLabels[severity] || severity}
        </Tag>
      ),
    },
    {
      title: '涉及金额',
      dataIndex: 'amount',
      key: 'amount',
      width: 150,
      render: (amount: number) => formatAmount(amount),
      sorter: (a: CaseItem, b: CaseItem) => (a.amount || 0) - (b.amount || 0),
    },
    {
      title: '年份',
      dataIndex: 'year',
      key: 'year',
      width: 80,
      render: (y: number) => y || '-',
    },
    {
      title: '标签',
      dataIndex: 'tags',
      key: 'tags',
      render: (tags: string[]) => (
        <Space size={[0, 4]} wrap>
          {(tags || []).slice(0, 3).map((tag) => (
            <Tag key={tag}>{tag}</Tag>
          ))}
          {(tags || []).length > 3 && <Tag>+{tags.length - 3}</Tag>}
        </Space>
      ),
    },
  ]

  return (
    <div>
      <PageHeader
        title="审计案例库"
        subtitle="查询和学习典型审计案例，获取整改建议"
      />

      <Spin spinning={loading}>
        <div style={{ padding: '0 24px 24px' }}>
          <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
            <Col xs={24} sm={8}>
              <Card>
                <Statistic
                  title="案例总数"
                  value={stats.total}
                  prefix={<FileTextOutlined />}
                  valueStyle={{ color: '#1E3A8A' }}
                />
              </Card>
            </Col>
            <Col xs={24} sm={8}>
              <Card>
                <Statistic
                  title="高风险案例"
                  value={stats.high_severity_count}
                  valueStyle={{ color: severityColors.high }}
                />
              </Card>
            </Col>
            <Col xs={24} sm={8}>
              <Card>
                <Statistic
                  title="涉及总金额"
                  value={stats.total_amount}
                  prefix="¥"
                  valueStyle={{ color: '#fa8c16' }}
                  formatter={(value) => (value as number).toLocaleString()}
                />
              </Card>
            </Col>
          </Row>

          <Card
            title="案例检索"
            extra={
              <Space wrap>
                <Input
                  placeholder="搜索关键词"
                  prefix={<SearchOutlined />}
                  value={keyword}
                  onChange={(e) => setKeyword(e.target.value)}
                  onPressEnter={handleSearch}
                  style={{ width: 200 }}
                  allowClear
                />
                <Select
                  placeholder="选择领域"
                  allowClear
                  style={{ width: 130 }}
                  value={domainFilter}
                  onChange={setDomainFilter}
                  options={DOMAIN_OPTIONS}
                />
                <Select
                  placeholder="严重程度"
                  allowClear
                  style={{ width: 110 }}
                  value={severityFilter}
                  onChange={setSeverityFilter}
                  options={SEVERITY_OPTIONS}
                />
                <Button type="primary" icon={<SearchOutlined />} onClick={handleSearch}>
                  搜索
                </Button>
                <Button icon={<ReloadOutlined />} onClick={handleReset}>
                  重置
                </Button>
              </Space>
            }
          >
            <Table
              columns={columns}
              dataSource={cases}
              rowKey="case_id"
              onRow={(record) => ({
                onClick: () => handleRowClick(record),
                style: { cursor: 'pointer' },
              })}
              pagination={{
                pageSize: 10,
                showSizeChanger: true,
                showTotal: (total) => `共 ${total} 条记录`,
              }}
              scroll={{ x: 900 }}
            />
          </Card>
        </div>
      </Spin>

      <Modal
        title="案例详情"
        open={detailModalVisible}
        onCancel={() => setDetailModalVisible(false)}
        width={800}
        footer={[
          <Button key="close" onClick={() => setDetailModalVisible(false)}>
            关闭
          </Button>,
          <Button
            key="remediation"
            type="primary"
            loading={remediationLoading}
            onClick={handleGenerateRemediation}
          >
            生成整改建议
          </Button>,
        ]}
      >
        {selectedCase && (
          <div>
            <Descriptions bordered column={1} size="small">
              <Descriptions.Item label="案例标题">{selectedCase.title}</Descriptions.Item>
              <Descriptions.Item label="领域">
                <Tag color={domainTagColors[selectedCase.domain]}>{selectedCase.domain}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="严重度">
                <Tag color={severityColors[selectedCase.severity]}>
                  {severityLabels[selectedCase.severity] || selectedCase.severity}
                </Tag>
              </Descriptions.Item>
              <Descriptions.Item label="涉及金额">
                {formatAmount(selectedCase.amount)}
              </Descriptions.Item>
              <Descriptions.Item label="年份">{selectedCase.year || '-'}</Descriptions.Item>
              <Descriptions.Item label="地区">{selectedCase.region || '-'}</Descriptions.Item>
              <Descriptions.Item label="案例描述">
                {selectedCase.description || selectedCase.summary}
              </Descriptions.Item>
            </Descriptions>

            {selectedCase.findings && selectedCase.findings.length > 0 && (
              <>
                <Divider style={{ margin: '12px 0' }} />
                <Card title="审计发现" size="small">
                  <List
                    size="small"
                    dataSource={selectedCase.findings}
                    renderItem={(item, index) => (
                      <List.Item>
                        <Space>
                          <Tag color="red">{index + 1}</Tag>
                          {item}
                        </Space>
                      </List.Item>
                    )}
                  />
                </Card>
              </>
            )}

            {selectedCase.regulations && selectedCase.regulations.length > 0 && (
              <>
                <Divider style={{ margin: '12px 0' }} />
                <Card title="法规依据" size="small">
                  <List
                    size="small"
                    dataSource={selectedCase.regulations}
                    renderItem={(item) => (
                      <List.Item>
                        <Tag color="blue">{item}</Tag>
                      </List.Item>
                    )}
                  />
                </Card>
              </>
            )}

            {selectedCase.remediation && (
              <>
                <Divider style={{ margin: '12px 0' }} />
                <Card title="整改措施" size="small">
                  {selectedCase.remediation}
                </Card>
              </>
            )}

            {selectedCase.lessons && (
              <>
                <Divider style={{ margin: '12px 0' }} />
                <Card title="经验教训" size="small">
                  {selectedCase.lessons}
                </Card>
              </>
            )}

            {selectedCase.tags && selectedCase.tags.length > 0 && (
              <div style={{ marginTop: 12 }}>
                <span style={{ marginRight: 8 }}>标签:</span>
                {selectedCase.tags.map((tag) => (
                  <Tag key={tag}>{tag}</Tag>
                ))}
              </div>
            )}
          </div>
        )}
      </Modal>

      <Modal
        title="AI 整改建议"
        open={remediationModalVisible}
        onCancel={() => setRemediationModalVisible(false)}
        width={700}
        footer={[
          <Button key="close" onClick={() => setRemediationModalVisible(false)}>
            关闭
          </Button>,
        ]}
      >
        {remediationResult && (
          <div style={{ lineHeight: 1.8 }}>
            {remediationResult.remediation && (
              <div style={{ whiteSpace: 'pre-wrap' }}>
                {typeof remediationResult.remediation === 'string'
                  ? (remediationResult.remediation.startsWith('{')
                    ? (() => {
                        try {
                          const parsed = JSON.parse(remediationResult.remediation);
                          return parsed.summary || '未识别到明显审计问题，建议人工复核。';
                        } catch { return remediationResult.remediation; }
                      })()
                    : remediationResult.remediation)
                  : JSON.stringify(remediationResult.remediation, null, 2)
                }
              </div>
            )}
            {remediationResult.lessons && (
              <>
                <Divider />
                <p><strong>经验教训:</strong> {remediationResult.lessons}</p>
              </>
            )}
            {remediationResult.regulations && remediationResult.regulations.length > 0 && (
              <>
                <Divider />
                <p><strong>相关法规:</strong></p>
                {remediationResult.regulations.map((r: string, i: number) => (
                  <Tag key={i} color="blue">{r}</Tag>
                ))}
              </>
            )}
          </div>
        )}
      </Modal>
    </div>
  )
}
