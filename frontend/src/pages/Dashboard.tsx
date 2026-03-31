import { useState, useEffect, useCallback } from 'react'
import {
  Card,
  Row,
  Col,
  Statistic,
  Table,
  Select,
  DatePicker,
  Button,
  Tag,
  Space,
  Typography,
  Spin,
  Progress,
  Badge,
  List,
  Typography as AntTypography,
  Alert,
} from 'antd'
import {
  FileTextOutlined,
  WarningOutlined,
  CheckCircleOutlined,
  RiseOutlined,
  FallOutlined,
  ReloadOutlined,
  DownloadOutlined,
  SyncOutlined,
  DashboardOutlined,
  ExperimentOutlined,
  SafetyOutlined,
  AuditOutlined,
} from '@ant-design/icons'
import {
  LineChart,
  Line,
  BarChart,
  Bar,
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
import { dashboardAPI, KPICard, PieChartData, ChartData, Issue } from '../services/dashboard'
import type { ColumnsType } from 'antd/es/table'

const { Title, Text } = Typography
const { RangePicker } = DatePicker

const COLORS = ['#1890ff', '#52c41a', '#faad14', '#f5222d', '#722ed1', '#13c2c2']

function Dashboard() {
  const [loading, setLoading] = useState(true)
  const [kpiCards, setKpiCards] = useState<KPICard[]>([])
  const [issuesDistribution, setIssuesDistribution] = useState<PieChartData[]>([])
  const [monthlyTrend, setMonthlyTrend] = useState<ChartData | null>(null)
  const [issuesTable, setIssuesTable] = useState<Issue[]>([])
  const [pagination, setPagination] = useState({ page: 1, page_size: 10, total: 0 })
  const [severityFilter, setSeverityFilter] = useState<string | undefined>()
  const [categoryFilter, setCategoryFilter] = useState<string | undefined>()
  const [realtimeMetrics, setRealtimeMetrics] = useState<any>(null)
  const [systemHealth, setSystemHealth] = useState<any>(null)
  const [activities, setActivities] = useState<any[]>([])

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
        setPagination(prev => ({ ...prev, total: issuesRes.data.pagination.total }))
      }
      if (healthRes.data.success) setSystemHealth(healthRes.data)
      if (realtimeRes.data.success) setRealtimeMetrics(realtimeRes.data.data)
      if (activityRes.data.success) setActivities(Array.isArray(activityRes.data.activities) ? activityRes.data.activities : [])
    } catch (error) {
      console.error('Failed to fetch dashboard data:', error)
      // 重置所有状态为安全值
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
    const interval = setInterval(fetchData, 30000) // 30秒刷新
    return () => clearInterval(interval)
  }, [fetchData])

  const handleTableChange = (pag: any) => {
    setPagination(prev => ({ ...prev, page: pag.current, page_size: pag.pageSize }))
  }

  const handleExport = async (format: 'csv' | 'json') => {
    const result = await dashboardAPI.exportData('issues', format)
    if (result.data.success) {
      console.log('Export ready:', result.data)
    }
  }

  const renderKPICard = (card: KPICard) => (
    <Card
      key={card.id}
      className="kpi-card"
      loading={loading}
      style={{ height: 140 }}
    >
      <div className="kpi-card-content">
        <div className="kpi-card-icon">
          {card.icon === 'audit' && <AuditOutlined style={{ fontSize: 28, color: '#1890ff' }} />}
          {card.icon === 'warning' && <WarningOutlined style={{ fontSize: 28, color: '#faad14' }} />}
          {card.icon === 'check' && <CheckCircleOutlined style={{ fontSize: 28, color: '#52c41a' }} />}
          {card.icon === 'accuracy' && <ExperimentOutlined style={{ fontSize: 28, color: '#722ed1' }} />}
        </div>
        <div className="kpi-card-info">
          <Text type="secondary">{card.title}</Text>
          <div className="kpi-value">{card.value}</div>
          <div className={`kpi-change ${card.trend}`}>
            {card.trend === 'up' ? <RiseOutlined /> : <FallOutlined />}
            <span>{Math.abs(card.change)}%</span>
            <Text type="secondary" style={{ fontSize: 12 }}>较上月</Text>
          </div>
        </div>
      </div>
    </Card>
  )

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
      render: (severity: string) => {
        const colorMap: Record<string, string> = {
          '重大': 'red',
          '重要': 'orange',
          '一般': 'blue',
        }
        return <Tag color={colorMap[severity] || 'default'}>{severity}</Tag>
      },
      sorter: (a, b) => {
        const order = ['一般', '重要', '重大']
        return (order.indexOf(a.severity) - order.indexOf(b.severity))
      },
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => {
        const statusMap: Record<string, { color: string; text: string }> = {
          '待处理': { color: 'default', text: '待处理' },
          '处理中': { color: 'processing', text: '处理中' },
          '已处理': { color: 'success', text: '已处理' },
          '已关闭': { color: 'default', text: '已关闭' },
        }
        const s = statusMap[status] || { color: 'default', text: status }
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

  return (
    <div className="dashboard-container fade-in">
      <div className="dashboard-header">
        <Title level={3}>
          <DashboardOutlined style={{ marginRight: 8 }} />
          数据仪表盘
        </Title>
        <Space>
          <Button icon={<SyncOutlined />} onClick={fetchData}>
            刷新数据
          </Button>
          <Button icon={<DownloadOutlined />} onClick={() => handleExport('csv')}>
            导出数据
          </Button>
        </Space>
      </div>

      {loading && <Spin tip="加载仪表盘数据..." />}

      <div className="dashboard-content" style={{ display: loading ? 'none' : 'block' }}>
        {/* KPI卡片区 */}
        <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
          {kpiCards.map(renderKPICard)}
        </Row>

        {/* 系统状态和实时指标 */}
        <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
          <Col span={12}>
            <Card title="系统健康状态" size="small">
              <List
                size="small"
                dataSource={systemHealth?.components || []}
                renderItem={(item: any) => (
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
          <Col span={12}>
            <Card title="实时运行指标" size="small">
              <Row gutter={[16, 8]}>
                <Col span={12}>
                  <Statistic
                    title="活跃会话"
                    value={realtimeMetrics?.active_sessions || 0}
                    prefix={<Badge count={realtimeMetrics?.active_sessions || 0} showZero color="#1890ff" />}
                  />
                </Col>
                <Col span={12}>
                  <Statistic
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

        {/* 图表区 */}
        <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
          <Col span={12}>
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
          <Col span={12}>
            <Card title="月度问题趋势">
              <ResponsiveContainer width="100%" height={280}>
                <LineChart data={monthlyTrend?.labels ? monthlyTrend.labels.map((label, i) => ({
                  month: label,
                  value: monthlyTrend?.values[i] || 0
                })) : []}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="month" />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Line
                    type="monotone"
                    dataKey="value"
                    name="问题数量"
                    stroke="#1890ff"
                    strokeWidth={2}
                    dot={{ fill: '#1890ff', r: 4 }}
                    activeDot={{ r: 6 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </Card>
          </Col>
        </Row>

        {/* 问题列表 */}
        <Card
          title="审计问题列表"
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
          <Table
            columns={issueColumns}
            dataSource={issuesTable}
            rowKey="id"
            pagination={{
              current: pagination.page,
              pageSize: pagination.page_size,
              total: pagination.total,
              showSizeChanger: true,
              showQuickJumper: true,
              showTotal: (total) => `共 ${total} 条`,
            }}
            onChange={handleTableChange}
            size="small"
            scroll={{ x: 1200 }}
          />
        </Card>

        {/* 最近活动 */}
        <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
          <Col span={24}>
            <Card title="最近活动" size="small">
              <List
                size="small"
                dataSource={activities}
                renderItem={(item: any, index: number) => (
                  <List.Item>
                    <List.Item.Meta
                      avatar={
                        <Badge count={index + 1} style={{ backgroundColor: '#1890ff' }} />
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
          </Col>
        </Row>
      </div>

      <style>{`
        .dashboard-container {
          padding: 24px;
          background: #f0f2f5;
          min-height: 100vh;
        }

        .dashboard-header {
          display: flex;
          justify-content: space-between;
          align-items: center;
          margin-bottom: 24px;
        }

        .kpi-card {
          transition: all 0.3s;
        }

        .kpi-card:hover {
          box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
          transform: translateY(-2px);
        }

        .kpi-card-content {
          display: flex;
          align-items: center;
          gap: 16px;
        }

        .kpi-card-icon {
          flex-shrink: 0;
        }

        .kpi-card-info {
          flex: 1;
        }

        .kpi-value {
          font-size: 28px;
          font-weight: bold;
          margin: 4px 0;
        }

        .kpi-change {
          display: flex;
          align-items: center;
          gap: 4px;
          font-size: 14px;
        }

        .kpi-change.up {
          color: #52c41a;
        }

        .kpi-change.down {
          color: #f5222d;
        }

        /* 响应式设计 */
        @media (max-width: 768px) {
          .dashboard-header {
            flex-direction: column;
            align-items: flex-start;
            gap: 16px;
          }
        }

        @media (max-width: 1200px) {
          .kpi-card {
            margin-bottom: 8px;
          }
        }
      `}</style>
    </div>
  )
}

export default Dashboard
