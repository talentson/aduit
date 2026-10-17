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
} from 'antd'
import {
  ReloadOutlined,
  CheckCircleOutlined,
  WarningOutlined,
  FileSearchOutlined,
  ExperimentOutlined,
} from '@ant-design/icons'
import { rulesAPI, type DomainRule } from '../../../api/cases'
import { PageHeader } from '../../../components/common'
import { useTranslation } from 'react-i18next'

const { TextArea } = Input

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

interface MatchedRule extends DomainRule {
  match_score?: number
  match_reason?: string
}

export default function Rules() {
  const { t: _t } = useTranslation()
  const [loading, setLoading] = useState(true)
  const [rules, setRules] = useState<DomainRule[]>([])
  const [stats, setStats] = useState({ total: 0, high_severity: 0, domains: 0 })
  const [domainFilter, setDomainFilter] = useState<string | undefined>()
  const [severityFilter, setSeverityFilter] = useState<string | undefined>()
  const [selectedRule, setSelectedRule] = useState<DomainRule | null>(null)
  const [detailModalVisible, setDetailModalVisible] = useState(false)
  const [matchText, setMatchText] = useState('')
  const [matchLoading, setMatchLoading] = useState(false)
  const [matchedRules, setMatchedRules] = useState<MatchedRule[]>([])
  const [matchResultVisible, setMatchResultVisible] = useState(false)

  const fetchRules = useCallback(async () => {
    setLoading(true)
    try {
      const data = await rulesAPI.list({
        domain: domainFilter,
        severity: severityFilter,
      })
      setRules(data.rules || [])
    } catch (err) {
      console.error('[Rules] 加载规则失败:', err)
      message.error('加载规则库失败，请稍后重试')
    } finally {
      setLoading(false)
    }
  }, [domainFilter, severityFilter])

  const fetchStats = useCallback(async () => {
    try {
      const data = await rulesAPI.getStats() as any
      const domainCount = data.by_domain ? Object.keys(data.by_domain).length : 0
      const highCount = data.by_severity?.high || 0
      setStats({
        total: data.total || 0,
        high_severity: highCount,
        domains: domainCount,
      })
    } catch (err) {
      console.error('[Rules] 加载统计失败:', err)
    }
  }, [])

  useEffect(() => {
    fetchRules()
    fetchStats()
  }, [fetchRules, fetchStats])

  const handleReset = useCallback(() => {
    setDomainFilter(undefined)
    setSeverityFilter(undefined)
  }, [])

  const handleRowClick = useCallback((record: DomainRule) => {
    setSelectedRule(record)
    setDetailModalVisible(true)
  }, [])

  const handleMatch = useCallback(async () => {
    if (!matchText.trim()) {
      message.warning('请输入需要检测的文本内容')
      return
    }
    setMatchLoading(true)
    try {
      const data = await rulesAPI.match(matchText, domainFilter, severityFilter) as any
      const matches = data.matches || data.rules || data.results || []
      setMatchedRules(matches)
      setMatchResultVisible(true)
      if (matches.length === 0) {
        message.success('未检测到违规风险')
      } else {
        message.warning(`检测到 ${matches.length} 条可能违规的规则`)
      }
    } catch (err) {
      console.error('[Rules] 规则匹配失败:', err)
      message.error('规则检测失败，请稍后重试')
    } finally {
      setMatchLoading(false)
    }
  }, [matchText, domainFilter, severityFilter])

  const columns = [
    {
      title: '规则编号',
      dataIndex: 'code',
      key: 'code',
      width: 120,
      render: (code: string) => <Tag color="processing">{code}</Tag>,
    },
    {
      title: '规则名称',
      dataIndex: 'name',
      key: 'name',
      ellipsis: true,
      width: 200,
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
      title: '描述',
      dataIndex: 'description',
      key: 'description',
      ellipsis: true,
      render: (desc: string) => desc || '-',
    },
    {
      title: '法规依据',
      dataIndex: 'regulation',
      key: 'regulation',
      width: 200,
      ellipsis: true,
      render: (reg: string) => reg || '-',
    },
  ]

  return (
    <div>
      <PageHeader
        title="审计规则引擎"
        subtitle="管理审计领域规则，进行违规文本检测"
      />

      <Spin spinning={loading}>
        <div style={{ padding: '0 24px 24px' }}>
          <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
            <Col xs={24} sm={8}>
              <Card>
                <Statistic
                  title="规则总数"
                  value={stats.total}
                  prefix={<FileSearchOutlined />}
                  valueStyle={{ color: '#1E3A8A' }}
                />
              </Card>
            </Col>
            <Col xs={24} sm={8}>
              <Card>
                <Statistic
                  title="高风险规则"
                  value={stats.high_severity}
                  prefix={<WarningOutlined />}
                  valueStyle={{ color: severityColors.high }}
                />
              </Card>
            </Col>
            <Col xs={24} sm={8}>
              <Card>
                <Statistic
                  title="覆盖领域"
                  value={stats.domains}
                  prefix={<CheckCircleOutlined />}
                  valueStyle={{ color: '#52c41a' }}
                />
              </Card>
            </Col>
          </Row>

          <Card title="违规文本检测" style={{ marginBottom: 16 }}>
            <Space direction="vertical" style={{ width: '100%' }}>
              <TextArea
                rows={4}
                placeholder="请输入需要检测的文本内容，例如：合同条款、财务记录、工程报告等..."
                value={matchText}
                onChange={(e) => setMatchText(e.target.value)}
              />
              <Space wrap>
                <Select
                  placeholder="选择领域（可选）"
                  allowClear
                  style={{ width: 160 }}
                  value={domainFilter}
                  onChange={setDomainFilter}
                  options={DOMAIN_OPTIONS}
                />
                <Select
                  placeholder="严重程度（可选）"
                  allowClear
                  style={{ width: 140 }}
                  value={severityFilter}
                  onChange={setSeverityFilter}
                  options={SEVERITY_OPTIONS}
                />
                <Button
                  type="primary"
                  icon={<ExperimentOutlined />}
                  loading={matchLoading}
                  onClick={handleMatch}
                >
                  检测违规
                </Button>
                <Button onClick={() => setMatchText('')}>清空</Button>
              </Space>
            </Space>
          </Card>

          <Card
            title="规则列表"
            extra={
              <Space wrap>
                <Select
                  placeholder="筛选领域"
                  allowClear
                  style={{ width: 140 }}
                  value={domainFilter}
                  onChange={setDomainFilter}
                  options={DOMAIN_OPTIONS}
                />
                <Select
                  placeholder="严重程度"
                  allowClear
                  style={{ width: 120 }}
                  value={severityFilter}
                  onChange={setSeverityFilter}
                  options={SEVERITY_OPTIONS}
                />
                <Button icon={<ReloadOutlined />} onClick={handleReset}>
                  重置筛选
                </Button>
              </Space>
            }
          >
            <Table
              columns={columns}
              dataSource={rules}
              rowKey="code"
              onRow={(record) => ({
                onClick: () => handleRowClick(record),
                style: { cursor: 'pointer' },
              })}
              pagination={{
                pageSize: 10,
                showSizeChanger: true,
                showTotal: (total) => `共 ${total} 条规则`,
              }}
              scroll={{ x: 1000 }}
            />
          </Card>
        </div>
      </Spin>

      <Modal
        title="规则详情"
        open={detailModalVisible}
        onCancel={() => setDetailModalVisible(false)}
        width={700}
        footer={[
          <Button key="close" onClick={() => setDetailModalVisible(false)}>
            关闭
          </Button>,
        ]}
      >
        {selectedRule && (
          <div>
            <Descriptions bordered column={1} size="small">
              <Descriptions.Item label="规则编号">
                <Tag color="processing">{selectedRule.code}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="规则名称">{selectedRule.name}</Descriptions.Item>
              <Descriptions.Item label="所属领域">
                <Tag color={domainTagColors[selectedRule.domain]}>{selectedRule.domain}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="严重程度">
                <Tag color={severityColors[selectedRule.severity]}>
                  {severityLabels[selectedRule.severity] || selectedRule.severity}
                </Tag>
              </Descriptions.Item>
              <Descriptions.Item label="规则描述">
                {selectedRule.description || '-'}
              </Descriptions.Item>
              <Descriptions.Item label="匹配模式">
                <code style={{ background: '#f5f5f5', padding: '4px 8px', borderRadius: 4 }}>
                  {selectedRule.pattern || '-'}
                </code>
              </Descriptions.Item>
              <Descriptions.Item label="法规依据">
                {selectedRule.regulation || '-'}
              </Descriptions.Item>
              <Descriptions.Item label="整改建议">
                {selectedRule.remediation || '-'}
              </Descriptions.Item>
            </Descriptions>
          </div>
        )}
      </Modal>

      <Modal
        title="违规检测结果"
        open={matchResultVisible}
        onCancel={() => setMatchResultVisible(false)}
        width={800}
        footer={[
          <Button key="close" onClick={() => setMatchResultVisible(false)}>
            关闭
          </Button>,
        ]}
      >
        {matchedRules.length > 0 ? (
          <List
            dataSource={matchedRules}
            renderItem={(rule, index) => (
              <List.Item>
                <Card
                  size="small"
                  style={{ width: '100%' }}
                  title={
                    <Space wrap>
                      <Tag color="red">{index + 1}</Tag>
                      <Tag color="processing">{rule.code}</Tag>
                      <span>{rule.name}</span>
                    </Space>
                  }
                >
                  <Space direction="vertical" style={{ width: '100%' }}>
                    <Space wrap>
                      <Tag color={domainTagColors[rule.domain] || 'default'}>
                        {rule.domain}
                      </Tag>
                      <Tag color={severityColors[rule.severity] || 'default'}>
                        {severityLabels[rule.severity] || rule.severity}风险
                      </Tag>
                      {rule.match_score !== undefined && (
                        <Tag color="orange">匹配度: {Math.round(rule.match_score * 100)}%</Tag>
                      )}
                    </Space>
                    <div>{rule.description}</div>
                    <div>
                      <strong>法规依据:</strong> {rule.regulation}
                    </div>
                    {rule.match_reason && (
                      <div style={{ color: '#f5222d' }}>
                        <strong>匹配原因:</strong> {rule.match_reason}
                      </div>
                    )}
                    {rule.remediation && (
                      <div style={{ background: '#fff7e6', padding: 8, borderRadius: 4 }}>
                        <strong>整改建议:</strong> {rule.remediation}
                      </div>
                    )}
                  </Space>
                </Card>
              </List.Item>
            )}
          />
        ) : (
          <div style={{ textAlign: 'center', padding: '40px 0' }}>
            <CheckCircleOutlined style={{ fontSize: 48, color: '#52c41a' }} />
            <p style={{ marginTop: 16, fontSize: 16 }}>未检测到违规风险</p>
          </div>
        )}
      </Modal>
    </div>
  )
}
