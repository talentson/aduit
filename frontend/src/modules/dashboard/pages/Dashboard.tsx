import { useState, useEffect, useCallback } from 'react'
import {
  Card,
  Row,
  Col,
  Statistic,
  Select,
  Button,
  Tag,
  Space,
  Typography,
  Spin,
  Progress,
  Badge,
  List,
  message,
} from 'antd'
import {
  WarningOutlined,
  CheckCircleOutlined,
  RiseOutlined,
  FallOutlined,
  ReloadOutlined,
  DownloadOutlined,
  ExperimentOutlined,
  AuditOutlined,
} from '@ant-design/icons'
import {
  LineChart,
  Line,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts'
import { dashboardAPI } from '../../../api'
import type { KPICard, PieChartData, ChartData, Issue } from '../../../types'
import type { ColumnsType } from 'antd/es/table'
import { PageHeader, DataTable, MetricCard } from '../../../components/common'
import styles from './Dashboard.module.css'

const { Text } = Typography

const COLORS = ['#1E3A8A', '#1890ff', '#52c41a', '#faad14', '#f5222d', '#722ed1']

const severityColorMap: Record<string, string> = {
  重大: 'red',
  重要: 'orange',
  一般: 'blue',
}

const statusColorMap: Record<string, { color: string; text: string }> = {
  待处理: { color: 'default', text: '待处理' },
  处理中: { color: 'processing', text: '处理中' },
  已处理: { color: 'success', text: '已处理' },
  已关闭: { color: 'default', text: '已关闭' },
}

const kpiIconMap: Record<string, React.ReactNode> = {
  audit: <AuditOutlined style={{ fontSize: 28, color: '#1E3A8A' }} />,
  warning: <WarningOutlined style={{ fontSize: 28, color: '#faad14' }} />,
  check: <CheckCircleOutlined style={{ fontSize: 28, color: '#52c41a' }} />,
  accuracy: <ExperimentOutlined style={{ fontSize: 28, color: '#722ed1' }} />,
}

export default function Dashboard() {
  const [loading, setLoading] = useState(true)
  const [kpiCards, setKpiCards] = useState<KPICard[]>([])
  const [issuesDistribution, setIssuesDistribution] = useState<PieChartData[]>([])
  const [monthlyTrend, setMonthlyTrend] = useState<ChartData | null>(null)
  const [issuesTable, setIssuesTable] = useState<Issue[]>([])
  const [pagination, setPagination] = useState({ page: 1, page_size: 10, total: 0 })
  const [severityFilter, setSeverityFilter] = useState<string | undefined>()
  const [categoryFilter, setCategoryFilter] = useState<string | undefined>()
  const [realtimeMetrics, setRealtimeMetrics] = useState<Record<string, number> | null>(null)
  const [systemHealth, setSystemHealth] = useState<{ components: Array<{ component: string; status: string; uptime: string }> } | null>(null)
  const [activities, setActivities] = useState<Array<{ description: string; user: string; timestamp: string; type: string }>>([])

  const fetchData = useCallback(async () => {
    setLoading(true)
    try {
      const [kpiRes, pieRes, trendRes, issuesRes, healthRes, realtimeRes, activityRes] = await Promise.all([
        dashboardAPI.getKPICards(),
        dashboardAPI.getIssuesDistribution(),
        dashboardAPI.getMonthlyTrend(),
        dashboardAPI.getIssuesTable({ page: pagination.page, page_size: pagination.page_size }),
        dashboardAPI.getSystemHealth(),
        dashboardAPI.getRealtimeMetrics(),
        dashboardAPI.getRecentActivities(8),
      ])

      if (kpiRes.data.success) setKpiCards(Array.isArray(kpiRes.data.cards) ? kpiRes.data.cards : [])
      if (pieRes.data.success) setIssuesDistribution(Array.isArray(pieRes.data.data) ? pieRes.data.data : [])
      if (trendRes.data.success) setMonthlyTrend(trendRes.data.data)
      if (issuesRes.data.success) {
        setIssuesTable(Array.isArray(issuesRes.data.data) ? issuesRes.data.data : [])
        setPagination(prev => ({ ...prev, total: issuesRes.data.pagination?.total ?? 0 }))
      }
      if (healthRes.data.success) setSystemHealth(healthRes.data)
      if (realtimeRes.data.success) setRealtimeMetrics(realtimeRes.data.data)
      if (activityRes.data.success) setActivities(Array.isArray(activityRes.data.activities) ? activityRes.data.activities : [])
    } catch {
      message.error('加载仪表盘数据失败，请稍后重试')
      setKpiCards([])
      setIssuesDistribution([])
      setMonthlyTrend(null)
      setIssuesTable([])
      setSystemHealth(null)
      setRealtimeMetrics(null)
      setActivities([])
    } finally {
      setLoading(false)
    }
  }, [pagination.page, pagination.page_size])

  useEffect(() => {
    fetchData()
    const interval = setInterval(fetchData, 30000)
    return () => clearInterval(interval)
  }, [fetchData])

  const handleTableChange: NonNullable<Parameters<typeof DataTable<Issue>>[0]['onChange']> = (pag) => {
    if ('current' in pag && 'pageSize' in pag) {
      setPagination(prev => ({ ...prev, page: pag.current as number, page_size: pag.pageSize as number }))
    }
  }

  const handleExport = async (format: 'csv' | 'json') => {
    try {
      const result = await dashboardAPI.exportData('issues', format)
      if (result.data.success) {
        message.success('导出成功')
      }
    } catch {
      message.error('导出数据失败')
    }
  }

  const handleRefresh = () => {
    fetchData()
    message.success('数据已刷新')
  }

  const filteredIssues = issuesTable.filter(issue => {
    if (severityFilter && issue.severity !== severityFilter) return false
    if (categoryFilter && issue.category !== categoryFilter) return false
    return true
  })

  const issueColumns: ColumnsType<Issue> = [
    {
      title: '问题ID',
      dataIndex: 'id',
      key: 'id',
      width: 100,
      render: (id: string) => <Tag>{id}</Tag>,
    },
    {
      title: '问题标题',
      dataIndex: 'title',
      key: 'title',
      ellipsis: true,
    },
    {
      title: '分类',
      dataIndex: 'category',
      key: 'category',
      width: 120,
      filters: [
        { text: '财务违规', value: '财务违规' },
        { text: '预算管理', value: '预算管理' },
        { text: '采购违规', value: '采购违规' },
        { text: '违反八项规定', value: '违反八项规定' },
      ],
      onFilter: (value, record) => record.category === value,
    },
    {
      title: '严重程度',
      dataIndex: 'severity',
      key: 'severity',
      width: 100,
      render: (severity: string) => (
        <Tag color={severityColorMap[severity] || 'default'}>{severity}</Tag>
      ),
      sorter: (a, b) => {
        const order = ['一般', '重要', '重大']
        return order.indexOf(a.severity) - order.indexOf(b.severity)
      },
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => {
        const s = statusColorMap[status] || { color: 'default', text: status }
        return <Tag color={s.color}>{s.text}</Tag>
      },
    },
    {
      title: '被审计单位',
      dataIndex: 'audit_target',
      key: 'audit_target',
      width: 120,
      ellipsis: true,
    },
    {
      title: '检出日期',
      dataIndex: 'detected_date',
      key: 'detected_date',
      width: 120,
      sorter: (a, b) => new Date(a.detected_date).getTime() - new Date(b.detected_date).getTime(),
      defaultSortOrder: 'descend',
    },
    {
      title: '置信度',
      dataIndex: 'confidence',
      key: 'confidence',
      width: 100,
      render: (conf: number) => (
        <Progress
          percent={Math.round(conf * 100)}
          size="small"
          strokeColor={conf >= 0.8 ? '#52c41a' : conf >= 0.6 ? '#faad14' : '#f5222d'}
        />
      ),
      sorter: (a, b) => a.confidence - b.confidence,
    },
  ]

  const chartData = monthlyTrend?.labels
    ? monthlyTrend.labels.map((label: string, i: number) => ({
        month: label,
        value: monthlyTrend?.values[i] || 0,
      }))
    : []

  return (
    <div className={styles.container}>
      <PageHeader
        title="数据仪表盘"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={handleRefresh}>
              刷新数据
            </Button>
            <Button icon={<DownloadOutlined />} onClick={() => handleExport('csv')}>
              导出数据
            </Button>
          </Space>
        }
      />

      <Spin spinning={loading} tip="加载仪表盘数据...">
        <div className={styles.content}>
          <Row gutter={[16, 16]} className={styles.section}>
            {kpiCards.map(card => (
              <Col xs={24} sm={12} lg={6} key={card.id}>
                <Card className={styles.kpiCard} hoverable>
                  <div className={styles.kpiContent}>
                    <div className={styles.kpiIcon}>
                      {kpiIconMap[card.icon] || <AuditOutlined />}
                    </div>
                    <div className={styles.kpiInfo}>
                      <Text type="secondary">{card.title}</Text>
                      <div className={styles.kpiValue}>{card.value}</div>
                      <div className={`${styles.kpiChange} ${styles[card.trend]}`}>
                        {card.trend === 'up' ? <RiseOutlined /> : <FallOutlined />}
                        <span>{Math.abs(card.change)}%</span>
                        <Text type="secondary" className={styles.kpiChangeText}>较上月</Text>
                      </div>
                    </div>
                  </div>
                </Card>
              </Col>
            ))}
          </Row>

          <Row gutter={[16, 16]} className={styles.section}>
            <Col xs={24} lg={12}>
              <Card title="系统健康状态" size="small">
                <List
                  size="small"
                  dataSource={systemHealth?.components || []}
                  renderItem={item => (
                    <List.Item>
                      <Space>
                        <Badge status={item.status === 'healthy' ? 'success' : 'warning'} />
                        <Text>{item.component}</Text>
                      </Space>
                      <Text type="secondary">运行时间: {item.uptime}</Text>
                    </List.Item>
                  )}
                />
              </Card>
            </Col>
            <Col xs={24} lg={12}>
              <Card title="实时运行指标" size="small">
                <Row gutter={[16, 8]}>
                  <Col span={12}>
                    <MetricCard
                      title="活跃会话"
                      value={realtimeMetrics?.active_sessions || 0}
                      prefix={<Badge count={realtimeMetrics?.active_sessions || 0} showZero color="#1E3A8A" />}
                    />
                  </Col>
                  <Col span={12}>
                    <MetricCard
                      title="请求/分钟"
                      value={realtimeMetrics?.requests_per_minute || 0}
                      suffix="RPM"
                    />
                  </Col>
                  <Col span={12}>
                    <Statistic
                      title="平均响应时间"
                      value={realtimeMetrics?.avg_response_time || 0}
                      suffix="秒"
                      valueStyle={{ color: (realtimeMetrics?.avg_response_time || 0) > 0.5 ? '#faad14' : '#52c41a' }}
                    />
                  </Col>
                  <Col span={12}>
                    <Statistic
                      title="错误率"
                      value={(realtimeMetrics?.error_rate || 0) * 100}
                      suffix="%"
                      valueStyle={{ color: (realtimeMetrics?.error_rate || 0) > 0.01 ? '#f5222d' : '#52c41a' }}
                    />
                  </Col>
                </Row>
              </Card>
            </Col>
          </Row>

          <Row gutter={[16, 16]} className={styles.section}>
            <Col xs={24} lg={12}>
              <Card title="问题分类分布">
                <ResponsiveContainer width="100%" height={280}>
                  <PieChart>
                    <Pie
                      data={issuesDistribution}
                      cx="50%"
                      cy="50%"
                      innerRadius={60}
                      outerRadius={100}
                      paddingAngle={2}
                      dataKey="value"
                      nameKey="name"
                      label={({ name, percentage }) => `${name}: ${percentage}%`}
                    >
                      {issuesDistribution.map((_, index) => (
                        <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </Card>
            </Col>
            <Col xs={24} lg={12}>
              <Card title="月度问题趋势">
                <ResponsiveContainer width="100%" height={280}>
                  <LineChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="month" />
                    <YAxis />
                    <Tooltip />
                    <Legend />
                    <Line
                      type="monotone"
                      dataKey="value"
                      name="问题数量"
                      stroke="#1E3A8A"
                      strokeWidth={2}
                      dot={{ fill: '#1E3A8A', r: 4 }}
                      activeDot={{ r: 6 }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </Card>
            </Col>
          </Row>

          <Card
            title="审计问题列表"
            className={styles.section}
            extra={
              <Space>
                <Select
                  placeholder="严重程度"
                  allowClear
                  style={{ width: 120 }}
                  onChange={setSeverityFilter}
                  options={[
                    { label: '重大', value: '重大' },
                    { label: '重要', value: '重要' },
                    { label: '一般', value: '一般' },
                  ]}
                />
                <Select
                  placeholder="问题分类"
                  allowClear
                  style={{ width: 140 }}
                  onChange={setCategoryFilter}
                  options={[
                    { label: '财务违规', value: '财务违规' },
                    { label: '预算管理', value: '预算管理' },
                    { label: '采购违规', value: '采购违规' },
                    { label: '违反八项规定', value: '违反八项规定' },
                  ]}
                />
              </Space>
            }
          >
            <DataTable<Issue>
              columns={issueColumns}
              data={filteredIssues}
              pagination={{
                current: pagination.page,
                pageSize: pagination.page_size,
                total: pagination.total,
              }}
              onChange={handleTableChange}
              scroll={{ x: 1200 }}
            />
          </Card>

          <Card title="最近活动" size="small" className={styles.section}>
            <List
              size="small"
              dataSource={activities}
              renderItem={(item, index) => (
                <List.Item>
                  <List.Item.Meta
                    avatar={
                      <Badge count={index + 1} style={{ backgroundColor: '#1E3A8A' }} />
                    }
                    title={item.description}
                    description={`${item.user} - ${new Date(item.timestamp).toLocaleString()}`}
                  />
                  <Tag color={
                    item.type === 'analysis' ? 'blue' :
                    item.type === 'import' ? 'green' :
                    item.type === 'export' ? 'orange' : 'purple'
                  }>
                    {item.type}
                  </Tag>
                </List.Item>
              )}
            />
          </Card>
        </div>
      </Spin>
    </div>
  )
}
