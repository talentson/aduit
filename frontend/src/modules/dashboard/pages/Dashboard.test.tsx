/**
 * 首页（Dashboard）数据来源测试 —— 钉住 N112 / N113：展示层不许造数据。
 *
 * 这组断言针对的是两类"看板说谎"，都不是数字算错，是**根本没有来源**：
 *
 * 1. 「审计问题列表」以前在 `summary.evidences.pending > 0` 时凭空造最多 10 行
 *    "待审证据 #N"：`severity` 按行号给（前两行"重大"）、`detected_date` 一律今天、
 *    `audit_target` 一律"审计项目"、`confidence` 是 `0.7 + Math.random() * 0.25`。
 *    现在这一张表只渲染 `GET /api/v1/findings` 真实返回的行（`app/api/findings.py:103`），
 *    库里没有结论就是空态 —— 所以"pending=3 但一条结论都没有"是这组断言的主用例。
 * 2. 「实时运行指标」四张卡里三张不是它说的那个东西：平均响应时间=硬编码 0.15 秒、
 *    错误率=`llm.primary_failures / 100` 截到 5%、请求/分钟=缓存命中+未命中 ÷ 运行秒数
 *    （把缓存事件当 HTTP 请求）。接不上的字段一律删掉，留下的每张卡都要说得出它读的是
 *    `/dashboard/summary` 里哪一个计数器。
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import Dashboard from './Dashboard'

// Dashboard 里的 `PageHeader` 用了 `useNavigate()`：没有 Router 上下文时它会抛，
// 而页面自己的 ErrorBoundary 会把整页兜成"出错"面板 —— 那样 5 条断言全都因为
// "该渲染的东西没渲染"而红，什么也测不到。所以每次 render 都包一层 MemoryRouter。
const renderDashboard = () => render(
  <MemoryRouter>
    <Dashboard />
  </MemoryRouter>,
)

vi.mock('./Dashboard.module.css', () => ({
  default: { container: 'container', section: 'section' },
}))

const { mockDashboardAPI, mockDashboardV2API, mockFindingsAPI, mockMessage } = vi.hoisted(() => ({
  mockDashboardAPI: {
    getStats: vi.fn(),
    getSummary: vi.fn(),
    getTrends: vi.fn(),
    getAuditLog: vi.fn(),
    getAuditLogStats: vi.fn(),
  },
  mockDashboardV2API: { getHealthDeep: vi.fn() },
  mockFindingsAPI: { list: vi.fn() },
  mockMessage: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))

vi.mock('../../../api', () => ({
  dashboardAPI: mockDashboardAPI,
  dashboardV2API: mockDashboardV2API,
  findingsAPI: mockFindingsAPI,
}))

vi.mock('antd', async () => {
  const actual = await vi.importActual<Record<string, unknown>>('antd')
  return { ...actual, message: mockMessage }
})

/** 后端 `api_success` 已被 axios 拦截器脱掉一层，所以 mock 直接返回内层对象。 */
const SUMMARY = {
  projects: { total: 2, active: 1, draft: 0 },
  // 关键：有待审证据，但库里一条"已落库的审计结论"都没有
  evidences: { total: 5, pending: 3, total_amount: 0 },
  knowledge: { total: 10 },
  rules: { total: 4, by_severity: { high: 1, medium: 2, low: 1 } },
  llm: { provider: 'deepseek', model: 'x', primary_failures: 2, has_fallback: false },
  cache: { size: 5, max_size: 100, hits: 40, misses: 10 },
  uptime_seconds: 950,
}

const FINDING_ROWS = [
  {
    id: 'f-1', project_id: 'p-9', module: 'bid_review', kind: 'collusion',
    title: '三家投标报价梯度异常', severity: 'high', source: 'rule', llm_provider: null,
    reviewed: false, reviewed_by: null, reviewed_at: null,
    created_by: 'u-1', created_at: '2026-03-01T10:00:00', detail: {},
  },
  {
    id: 'f-2', project_id: null, module: 'findings', kind: 'compliance',
    title: '超标准装修已确认', severity: 'medium', source: 'manual', llm_provider: null,
    reviewed: true, reviewed_by: 'u-2', reviewed_at: '2026-03-05T09:00:00',
    created_by: 'u-1', created_at: '2026-03-02T08:30:00', detail: {},
  },
]

/** `GET /dashboard/v2/health-deep` 的真实形状（`app/api/dashboard_v2.py:104-148`）。 */
const HEALTH_DEEP_OK = {
  overall: 'ok',
  checks: {
    cache: { ok: true, stats: { hits: 40, misses: 10 } },
    database: { status: 'connected' },
    memory: {},
  },
  timestamp: 1_700_000_000,
}

beforeEach(() => {
  vi.clearAllMocks()
  mockDashboardAPI.getStats.mockResolvedValue({
    total_projects: 2, active_projects: 1, total_evidences: 5, pending_reviews: 7,
  })
  mockDashboardAPI.getSummary.mockResolvedValue(SUMMARY)
  mockDashboardAPI.getTrends.mockResolvedValue({ points: [] })
  mockDashboardAPI.getAuditLog.mockResolvedValue({ items: [] })
  mockFindingsAPI.list.mockResolvedValue({ items: FINDING_ROWS, total: FINDING_ROWS.length })
  mockDashboardV2API.getHealthDeep.mockResolvedValue(HEALTH_DEEP_OK)
})

describe('审计问题列表：只渲染后端真的有的行', () => {
  it('后端一条结论都没有时，即使有 3 条待审证据也不造行', async () => {
    mockFindingsAPI.list.mockResolvedValue({ items: [], total: 0 })
    renderDashboard()
    await waitFor(() => expect(screen.getByText('审计问题列表')).toBeTruthy())
    expect(screen.queryByText(/待审证据/)).toBeNull()
  })

  it('渲染的每一行都来自 GET /api/v1/findings，严重级与被审计状态按库里那一条走', async () => {
    renderDashboard()
    await waitFor(() => expect(screen.getByText('三家投标报价梯度异常')).toBeTruthy())
    expect(screen.getByText('超标准装修已确认')).toBeTruthy()
    // high → 重大；库里没复核的显示"待复核"，复核过的显示"已复核"（不是"待处理"这种含糊话）
    expect(screen.getByText('重大')).toBeTruthy()
    expect(screen.getByText('待复核')).toBeTruthy()
    expect(screen.getByText('已复核')).toBeTruthy()
    expect(mockFindingsAPI.list).toHaveBeenCalled()
  })

  it('不再出现没有来源的"置信度"列，也不把项目 ID 叫成"被审计单位"', async () => {
    renderDashboard()
    await waitFor(() => expect(screen.getByText('三家投标报价梯度异常')).toBeTruthy())
    expect(screen.queryByText('置信度')).toBeNull()
    expect(screen.queryByText('被审计单位')).toBeNull()
  })
})

describe('运行指标：每张卡都说得出读数来自哪个计数器', () => {
  it('硬编码与错口径的四张卡不再出现', async () => {
    renderDashboard()
    await waitFor(() => expect(screen.getByText('审计问题列表')).toBeTruthy())
    expect(screen.queryByText('平均响应时间')).toBeNull()
    expect(screen.queryByText('错误率')).toBeNull()
    expect(screen.queryByText('请求/分钟')).toBeNull()
    expect(screen.queryByText('活跃会话')).toBeNull()
    // 0.15 这个常数以前是"平均响应时间"的值
    expect(screen.queryByText(/0\.15/)).toBeNull()
  })

  it('留下的卡片读的是 summary 里真实的计数器', async () => {
    renderDashboard()
    await waitFor(() => expect(screen.getByText('在办项目')).toBeTruthy())
    expect(screen.getByText('LLM 失败次数')).toBeTruthy()
    expect(screen.getByText('进程运行时长')).toBeTruthy()
    // 数值要从**同一张卡**里读出来：`getByText('2')` 会命中 KPI 里的"项目总数 2"，
    // 那等于用别的卡的数替这张卡作证。
    const cardOf = (title: string) => {
      const el = screen.getByText(title).closest('.ant-statistic')
      expect(el, `找不到标题为「${title}」的统计卡`).not.toBeNull()
      return el as HTMLElement
    }
    expect(cardOf('在办项目').textContent).toContain('1')
    expect(cardOf('进程运行时长').textContent).toContain('950')
    expect(cardOf('LLM 失败次数').textContent).toContain('2')
  })
})

describe('系统健康状态：绿点必须是探出来的（复审 R1 的 S1）', () => {
  it('探测说数据库断了，首页就不给数据库发绿点', async () => {
    mockDashboardV2API.getHealthDeep.mockResolvedValue({
      overall: 'degraded',
      checks: {
        cache: { ok: true, stats: { hits: 40 } },
        database: { status: 'disconnected', message: 'unable to open database file' },
      },
      timestamp: 1_700_000_000,
    })
    renderDashboard()
    await waitFor(() => expect(screen.getByText('数据库')).toBeTruthy())
    const row = screen.getByText('数据库').closest('li') as HTMLElement
    expect(row.textContent).toContain('unable to open database file')
    expect(row.querySelector('.ant-badge-status-success')).toBeNull()
    expect(row.querySelector('.ant-badge-status-error')).toBeTruthy()
  })

  it('探测请求本身失败时，明说"未知"，不保留上一次的健康形状', async () => {
    mockDashboardV2API.getHealthDeep.mockRejectedValue(new Error('boom'))
    renderDashboard()
    await waitFor(() => expect(screen.getByText('健康探测')).toBeTruthy())
    expect(screen.getByText('健康探测').closest('li')?.textContent).toContain('组件状态未知')
    expect(screen.queryByText('数据库')).toBeNull()
  })

  it('没有探测器的组件不再被冒充成 healthy，运行时间这个前缀也不再说瞎话', async () => {
    renderDashboard()
    await waitFor(() => expect(screen.getByText('LLM 提供方')).toBeTruthy())
    const llmRow = screen.getByText('LLM 提供方').closest('li') as HTMLElement
    expect(llmRow.textContent).toContain('未探测')
    expect(llmRow.querySelector('.ant-badge-status-success')).toBeNull()
    // 三行都冠以「运行时间:」时，实测会印出 `运行时间: deepseek` 这种句子
    expect(screen.queryByText(/运行时间:/)).toBeNull()
    // 默认这份 mock 是"探测通过"，所以绿话必须由探测说出来（不是写死的）
    expect(screen.getByText('数据库').closest('li')?.textContent).toContain('连接正常')
  })
})

describe('KPI 卡：没有算过的东西不许印（复审 R1 的 S2/S4）', () => {
  it('八张卡上的 trend/change 是写死的字面量，所以"较上月"那一行整条不许出现', async () => {
    renderDashboard()
    await waitFor(() => expect(screen.getByText('项目总数')).toBeTruthy())
    expect(screen.queryByText('较上月')).toBeNull()
    expect(screen.queryByText(/^0%$/)).toBeNull()
  })
})

describe('卡片标题要说得出数的是谁（复审 R1 的 S3 / S7）', () => {
  it('规则定义的级别分布不再被叫成「问题分类分布」', async () => {
    renderDashboard()
    await waitFor(() => expect(screen.getByText('规则库按风险级别')).toBeTruthy())
    // `summary.rules.by_severity` 遍历的是 `eng._rules`（规则**定义**条数，`app/api/dashboard.py:142-148`）
    expect(screen.queryByText('问题分类分布')).toBeNull()
    // 趋势取的是 `metric=evidences, granularity=day`，既不是月度也不是"问题"
    expect(screen.queryByText('月度问题趋势')).toBeNull()
    expect(screen.getByText('证据量趋势（按日）')).toBeTruthy()
  })

  it('汇总拿不到时的兜底那一格数的是待审证据，不是待审项目', async () => {
    // 兜底分支只在 `summary` 不可用时生效：`pending_reviews` 实测是
    // `COUNT(Evidence.id WHERE status='pending')`（`app/api/audit.py:453`）
    mockDashboardAPI.getSummary.mockRejectedValue(new Error('汇总不可用'))
    renderDashboard()
    await waitFor(() => expect(screen.getByText('待审证据')).toBeTruthy())
    expect(screen.queryByText('待审项目')).toBeNull()
    const card = screen.getByText('待审证据').closest('.ant-card') as HTMLElement
    expect(card.textContent).toContain('7')  // fixture: stats.pending_reviews = 7
  })
})
