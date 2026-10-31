import { useState, useEffect, useCallback, useMemo } from 'react'
import {
  Card,
  Row,
  Col,
  Select,
  Button,
  Tag,
  Space,
  Typography,
  Spin,
  Badge,
  List,
  Empty,
  message,
} from 'antd'
import {
  WarningOutlined,
  CheckCircleOutlined,
  ReloadOutlined,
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
import { dashboardAPI, dashboardV2API, findingsAPI } from '../../../api'
import type { AuditFindingRow } from '../../../api'
import type { KPICard, PieChartData, ChartData, Issue, DashboardSystemHealthResponse } from '../../../types'
import { PageHeader, DataTable, MetricCard, ErrorBoundary, EmptyState } from '../../../components/common'
import type { DataTableColumn } from '../../../components/common/DataTable'
import { formatDate } from '../../../utils/helpers'
import styles from './Dashboard.module.css'

const { Text } = Typography

const COLORS = ['#1E3A8A', '#1890ff', '#52c41a', '#faad14', '#f5222d', '#722ed1']

const severityColorMap: Record<string, string> = {
  重大: 'red',
  重要: 'orange',
  一般: 'blue',
}

/**
 * `audit_findings.severity` 存的是归一化后的英文 token（口径见 `app/services/finding_service.py:normalize_severity`），
 * 中文只作为入参被接受。翻译放在展示层，翻不出来就原样显示 —— 不许在这里"兜底成 medium"，
 * 那等于把一条没归一化干净的老行谎报成中等风险。
 */
const SEVERITY_LABELS: Record<string, string> = { high: '重大', medium: '重要', low: '一般' }

/** 排序用：认不出来的取值排在最前面，而不是被当成"最低级"沉底。 */
const SEVERITY_RANK = ['一般', '重要', '重大']

/** 状态只有后端给得出的那两种：`reviewed` 是一个布尔，没有更细的状态机。 */
const statusColorMap: Record<string, { color: string; text: string }> = {
  待复核: { color: 'default', text: '待复核' },
  已复核: { color: 'success', text: '已复核' },
}

const toIssue = (row: AuditFindingRow): Issue => ({
  id: row.id,
  title: row.title,
  category: row.kind,
  severity: SEVERITY_LABELS[row.severity] || row.severity,
  status: row.reviewed ? '已复核' : '待复核',
  module: row.module,
  project_id: row.project_id,
  // 后端没有"检出时间"这一列，`created_at` 就是这一行进库的那一刻
  detected_date: row.created_at || '',
})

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
  const [runtimeCounters, setRuntimeCounters] = useState<Record<string, number> | null>(null)
  const [systemHealth, setSystemHealth] = useState<DashboardSystemHealthResponse | null>(null)
  const [activities, setActivities] = useState<Array<{ description: string; user: string; timestamp: string; type: string }>>([])

  const fetchData = useCallback(async () => {
    setLoading(true)
    try {
      // 并行请求: 项目统计 + 仪表盘汇总 + 已落库的审计结论 + 深度健康探测 + 趋势 + 审计日志
      const [statsResult, summaryResult, findingsResult, healthResult, trendsResult, auditLogResult] = await Promise.allSettled([
        dashboardAPI.getStats(),
        dashboardAPI.getSummary(),
        findingsAPI.list({ limit: 10 }),
        dashboardV2API.getHealthDeep(),
        dashboardAPI.getTrends({ metric: 'evidences', granularity: 'day', bucket_count: 14 }),
        dashboardAPI.getAuditLog({ limit: 10 }),
      ])

      // 1. 处理项目统计（兼容旧逻辑）
      // KPI 上以前还带 `trend:'up'` + `change:0`，渲染层据此在每张卡下面印「↑ 0% 较上月」——
      // 没有任何地方算过环比，所以那一行整条删掉（见下面的 KPI 渲染）。
      if (statsResult.status === 'fulfilled' && statsResult.value) {
        const stats = statsResult.value as any
        setKpiCards([
          { id: '1', title: '项目总数', value: stats.total_projects || 0, icon: 'audit' },
          { id: '2', title: '进行中', value: stats.active_projects || 0, icon: 'warning' },
          { id: '3', title: '证据总量', value: stats.total_evidences || 0, icon: 'check' },
          // `pending_reviews` 实测是 `COUNT(Evidence.id WHERE status='pending')`
          // （`app/api/audit.py:453`），数的是**待审证据**，不是待审项目。
          { id: '4', title: '待审证据', value: stats.pending_reviews || 0, icon: 'accuracy' },
        ])
      }

      // 2. 处理仪表盘汇总数据（更丰富的 KPI）
      if (summaryResult.status === 'fulfilled' && summaryResult.value) {
        const summary = summaryResult.value as any
        // 用汇总数据覆盖 KPI（更全面）
        if (summary.projects || summary.evidences || summary.knowledge) {
          setKpiCards([
            { id: '1', title: '项目总数', value: summary.projects?.total || 0, icon: 'audit' },
            { id: '2', title: '进行中项目', value: summary.projects?.active || 0, icon: 'warning' },
            { id: '3', title: '证据总量', value: summary.evidences?.total || 0, icon: 'check' },
            { id: '4', title: '知识库条目', value: summary.knowledge?.total || 0, icon: 'accuracy' },
          ])
        }
        // 问题分布（从rules.by_severity构建）
        // ⚠️ 名字要说得出口：`summary.rules.by_severity` 数的是**规则定义条数**
        // （`app/api/dashboard.py:142-148` 遍历 `eng._rules` 按 `r.severity` 计数），
        // 不是"检出的问题"。所以这张卡现在叫「规则库按风险级别」。
        if (summary.rules?.by_severity) {
          const sev = summary.rules.by_severity
          const total = (sev.high || 0) + (sev.medium || 0) + (sev.low || 0)
          const items: PieChartData[] = []
          if (sev.high) items.push({ name: '高风险', value: sev.high, percentage: total > 0 ? Math.round(sev.high / total * 100) : 0 })
          if (sev.medium) items.push({ name: '中风险', value: sev.medium, percentage: total > 0 ? Math.round(sev.medium / total * 100) : 0 })
          if (sev.low) items.push({ name: '低风险', value: sev.low, percentage: total > 0 ? Math.round(sev.low / total * 100) : 0 })
          if (items.length === 0 && summary.rules?.total) {
            items.push({ name: '规则总数', value: summary.rules.total, percentage: 100 })
          }
          setIssuesDistribution(items)
        }
        // 运行计数（N113）：以前这四张卡里三张不是它说的那个东西 ——
        // 「平均响应时间」是硬编码 0.15 秒，「错误率」是 `primary_failures / 100` 再截到 5%，
        // 「请求/分钟」把缓存命中+未命中当成 HTTP 请求。现在留下的每一张都要说得出
        // 它读的是 `/dashboard/summary` 里哪一个计数器，接不上来源的一律删掉。
        setRuntimeCounters({
          active_projects: summary.projects?.active || 0,
          uptime_seconds: summary.uptime_seconds || 0,
          llm_primary_failures: summary.llm?.primary_failures || 0,
        })
      }

      // 2a. 系统健康：只报 `GET /dashboard/v2/health-deep` 真探出来的东西。
      // 以前这三行的 `status: 'healthy'` 是**写死在渲染层**的（`app/api/dashboard.py` 把
      // 读库失败咽成 0 并照样回 200），所以数据库断了首页也亮绿点；而真正会去
      // `cache.set/get` 一次、并调 `db.health()` 的探测口一直在那儿（`app/api/dashboard_v2.py:104`，
      // 只要登录就能拿）。LLM 那一行没有探测器，就标 `unknown` 并写清它是"配置"不是"健康"。
      const llmProvider = summaryResult.status === 'fulfilled'
        ? ((summaryResult.value as any)?.llm?.provider as string | undefined)
        : undefined
      if (healthResult.status === 'fulfilled' && healthResult.value) {
        const hd = healthResult.value as {
          overall?: string
          checks?: Record<string, { ok?: boolean; status?: string; error?: string; message?: string; stats?: { hits?: number } }>
        }
        const db = hd.checks?.database
        const cache = hd.checks?.cache
        const dbUp = db?.status === 'connected' || db?.ok === true
        const cacheUp = cache?.ok === true
        setSystemHealth({
          success: hd.overall === 'ok',
          components: [
            {
              component: '数据库',
              status: dbUp ? 'healthy' : 'degraded',
              detail: dbUp ? '探测：连接正常' : `探测失败：${db?.error || db?.message || db?.status || '未知'}`,
            },
            {
              component: '缓存',
              status: cacheUp ? 'healthy' : 'degraded',
              detail: cacheUp ? `探测：写入读回一致，命中 ${cache?.stats?.hits ?? 0}` : `探测失败：${cache?.error || '未知'}`,
            },
            {
              component: 'LLM 提供方',
              status: 'unknown',
              detail: llmProvider ? `已配置（未探测）：${llmProvider}` : '未配置（未探测）',
            },
          ],
        })
      } else {
        // 探测本身失败 ⇒ 不许保留上一次的绿点，也不许写"正常"
        setSystemHealth({
          success: false,
          components: [{ component: '健康探测', status: 'degraded', detail: 'health-deep 请求失败，组件状态未知' }],
        })
      }

      // 2b. 审计问题列表：只渲染 `GET /api/v1/findings` 真返回的行（N112）。
      // 这一支失败/为空都要把表清空 —— 原实现是"summary 里有待审证据就现造最多 10 行"，
      // 严重级按行号给、置信度用 Math.random()，所以取数失败时它照样能"填满"这张表。
      if (findingsResult.status === 'fulfilled' && findingsResult.value) {
        const found = findingsResult.value as { items?: AuditFindingRow[]; total?: number }
        const rows = Array.isArray(found.items) ? found.items : []
        setIssuesTable(rows.map(toIssue))
        setPagination(prev => ({ ...prev, total: typeof found.total === 'number' ? found.total : rows.length }))
      } else {
        setIssuesTable([])
        setPagination(prev => ({ ...prev, total: 0 }))
      }

      // 3. 处理趋势数据
      if (trendsResult.status === 'fulfilled' && trendsResult.value) {
        const trends = trendsResult.value as any
        if (trends.points && Array.isArray(trends.points)) {
          setMonthlyTrend({
            labels: trends.points.map((p: any) => p.label || ''),
            values: trends.points.map((p: any) => p.value || 0),
          })
        }
      }

      // 4. 处理审计日志（最近活动）
      if (auditLogResult.status === 'fulfilled' && auditLogResult.value) {
        const logData = auditLogResult.value as any
        const logItems = Array.isArray(logData?.items) ? logData.items : []
        setActivities(logItems.map((entry: any) => ({
          description: `${entry.action || ''} ${entry.target || ''}`.trim(),
          user: entry.actor || '系统',
          timestamp: entry.timestamp || new Date().toISOString(),
          type: entry.action?.includes('analysis') ? 'analysis'
            : entry.action?.includes('import') ? 'import'
            : entry.action?.includes('export') ? 'export'
            : 'other',
        })))
      }
    } catch (err) {
      console.error('[Dashboard] 加载数据失败:', err)
      message.error('加载数据失败，请稍后重试')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchData()
    const interval = setInterval(fetchData, 30000)
    return () => clearInterval(interval)
  }, [fetchData])

  const handleTableChange = useCallback<NonNullable<Parameters<typeof DataTable<Issue>>[0]['onChange']>>((pag) => {
    if ('current' in pag && 'pageSize' in pag) {
      setPagination(prev => ({ ...prev, page: pag.current as number, page_size: pag.pageSize as number }))
    }
  }, [])

  const handleRefresh = useCallback(async () => {
    // 以前这里 `fetchData()` 不 await 就立刻弹「数据已刷新」：那六个请求是 `allSettled`，
    // 按钮点下去时一个都还没回，提示已经在说"刷新完了"。失败时 `fetchData` 自己会报错，
    // 所以这里只在全部落定后报成功。
    await fetchData()
    message.success('数据已刷新')
  }, [fetchData])

  const filteredIssues = useMemo(() => {
    return issuesTable.filter(issue => {
      if (severityFilter && issue.severity !== severityFilter) return false
      if (categoryFilter && issue.category !== categoryFilter) return false
      return true
    })
  }, [issuesTable, severityFilter, categoryFilter])

  /** 过滤项从**已经在表里的那些行**里取（N112 的同族：以前这里硬编码了四个中文分类，
   *  而库里 `kind` 存的是 collusion/compliance 这类英文 token，那四个选项永远筛不出任何东西）。 */
  const categoryOptions = useMemo(
    () => Array.from(new Set(issuesTable.map(i => i.category))).sort(),
    [issuesTable],
  )
  const severityOptions = useMemo(
    () => Array.from(new Set(issuesTable.map(i => i.severity))),
    [issuesTable],
  )

  const issueColumns: DataTableColumn<Issue>[] = useMemo(() => [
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
      filters: categoryOptions.map(c => ({ text: c, value: c })),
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
      sorter: (a, b) => SEVERITY_RANK.indexOf(a.severity) - SEVERITY_RANK.indexOf(b.severity),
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
      title: '产出模块',
      dataIndex: 'module',
      key: 'module',
      width: 120,
      ellipsis: true,
    },
    {
      title: '项目/记录 ID',
      dataIndex: 'project_id',
      key: 'project_id',
      width: 140,
      ellipsis: true,
      // 结论没挂项目时后端给的就是 null —— 显示"无归属"，不显示成空串或占位编号
      render: (v: string | null) => v || '无归属',
    },
    {
      title: '检出日期',
      dataIndex: 'detected_date',
      key: 'detected_date',
      width: 140,
      render: (v: string) => (v ? formatDate(v) : '—'),
      sorter: (a, b) => new Date(a.detected_date).getTime() - new Date(b.detected_date).getTime(),
      defaultSortOrder: 'descend',
    },
    // 以前这里还有一列「置信度」，读的是 `Math.random()` 造出来的数；
    // 后端 `audit_findings` 没有任何置信度列，所以删列，不去找来源假装补上。
  ], [categoryOptions, severityOptions])

  const chartData = useMemo(() => {
    return monthlyTrend?.labels
      ? monthlyTrend.labels.map((label: string, i: number) => ({
          month: label,
          value: monthlyTrend?.values[i] || 0,
        }))
      : []
  }, [monthlyTrend])

  const paginationConfig = useMemo(() => ({
    current: pagination.page,
    pageSize: pagination.page_size,
    total: pagination.total,
  }), [pagination.page, pagination.page_size, pagination.total])

  const pageHeaderExtra = useMemo(() => (
    <Space>
      <Button icon={<ReloadOutlined />} onClick={handleRefresh}>
        刷新数据
      </Button>
    </Space>
  ), [handleRefresh])

  return (
    <ErrorBoundary>
      <div className={styles.container}>
        <PageHeader
          title="数据仪表盘"
          extra={pageHeaderExtra}
        />

        <Spin spinning={loading}>
          <div className={styles.content}>
            <Row gutter={[16, 16]} className={styles.section}>
              {kpiCards.length > 0 ? (
                kpiCards.map(card => (
                  <Col xs={24} sm={12} lg={6} key={card.id}>
                    <Card className={styles.kpiCard} hoverable>
                      <div className={styles.kpiContent}>
                        <div className={styles.kpiIcon}>
                          {kpiIconMap[card.icon!] || <AuditOutlined />}
                        </div>
                        <div className={styles.kpiInfo}>
                          <Text type="secondary">{card.title}</Text>
                          <div className={styles.kpiValue}>{card.value}</div>
                          {/* 这里原来印的是「↑ 0% 较上月」：`trend`/`change` 两个字段在
                              八个 KPI 构造点上是写死的字面量（'up' / 0），没有任何地方算过环比。 */}
                        </div>
                      </div>
                    </Card>
                  </Col>
                ))
              ) : (
                !loading && (
                  <Col span={24}>
                    <EmptyState description="暂无KPI数据" />
                  </Col>
                )
              )}
            </Row>

            <Row gutter={[16, 16]} className={styles.section}>
              <Col xs={24} lg={12}>
                <Card title="系统健康状态" size="small">
                  {systemHealth?.components?.length ? (
                    <List
                      size="small"
                      dataSource={systemHealth.components}
                      renderItem={item => (
                        <List.Item>
                          <Space>
                            <Badge status={item.status === 'healthy' ? 'success' : item.status === 'degraded' ? 'error' : 'default'} />
                            <Text>{item.component}</Text>
                          </Space>
                          {/* 以前这一栏的标签写死成「运行时间:」，而三行里一行是提供方名字、
                              一行是命中计数 —— 实测印出 `运行时间: deepseek`。改成如实的 detail。 */}
                          <Text type="secondary">{item.detail}</Text>
                        </List.Item>
                      )}
                    />
                  ) : (
                    !loading && <Empty description="暂无系统健康数据" image={Empty.PRESENTED_IMAGE_SIMPLE} />
                  )}
                </Card>
              </Col>
              <Col xs={24} lg={12}>
                <Card title="进程运行计数（自启动以来）" size="small">
                  {runtimeCounters ? (
                    <Row gutter={[16, 8]}>
                      <Col span={8}>
                        <MetricCard
                          title="在办项目"
                          value={runtimeCounters.active_projects || 0}
                          prefix={<Badge count={runtimeCounters.active_projects || 0} showZero color="#1E3A8A" />}
                        />
                      </Col>
                      <Col span={8}>
                        <MetricCard
                          title="进程运行时长"
                          value={runtimeCounters.uptime_seconds || 0}
                          suffix="秒"
                        />
                      </Col>
                      <Col span={8}>
                        <MetricCard
                          title="LLM 失败次数"
                          value={runtimeCounters.llm_primary_failures || 0}
                        />
                      </Col>
                    </Row>
                  ) : (
                    !loading && <Empty description="暂无运行计数" image={Empty.PRESENTED_IMAGE_SIMPLE} />
                  )}
                </Card>
              </Col>
            </Row>

            <Row gutter={[16, 16]} className={styles.section}>
              <Col xs={24} lg={12}>
                <Card title="规则库按风险级别">
                  {issuesDistribution.length > 0 ? (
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
                  ) : (
                    !loading && <Empty description="暂无问题分布数据" image={Empty.PRESENTED_IMAGE_SIMPLE} />
                  )}
                </Card>
              </Col>
              <Col xs={24} lg={12}>
                <Card title="证据量趋势（按日）">
                  {chartData.length > 0 ? (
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
                          name="证据数"
                          stroke="#1E3A8A"
                          strokeWidth={2}
                          dot={{ fill: '#1E3A8A', r: 4 }}
                          activeDot={{ r: 6 }}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  ) : (
                    !loading && <Empty description="暂无趋势数据" image={Empty.PRESENTED_IMAGE_SIMPLE} />
                  )}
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
                    options={severityOptions.map(s => ({ label: s, value: s }))}
                  />
                  <Select
                    placeholder="问题分类"
                    allowClear
                    style={{ width: 140 }}
                    onChange={setCategoryFilter}
                    options={categoryOptions.map(c => ({ label: c, value: c }))}
                  />
                </Space>
              }
            >
              <DataTable<Issue>
                columns={issueColumns}
                data={filteredIssues}
                pagination={paginationConfig}
                onChange={handleTableChange}
                scroll={{ x: 1200 }}
              />
            </Card>

            <Card title="最近活动" size="small" className={styles.section}>
              {activities.length > 0 ? (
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
                        description={`${item.user} - ${formatDate(item.timestamp)}`}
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
              ) : (
                !loading && <Empty description="暂无最近活动" image={Empty.PRESENTED_IMAGE_SIMPLE} />
              )}
            </Card>
          </div>
        </Spin>
      </div>
    </ErrorBoundary>
  )
}
