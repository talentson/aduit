/**
 * KnowledgeGraph 页面测试 - Round 105（Phase 3 Task 4 复核）
 * 测试目标：知识图谱页面的渲染、搜索、节点点击等核心功能
 *
 * 2026-10-21（Phase 3 Task 4）：本文件原有 16 条红，根因不在断言而在 mock 的形状 ——
 * 见下面 vi.mock('../../../api') 处的注释。修好 mock 之后逐条对照过组件
 * `KnowledgeGraph.tsx` 当前的真实形状（canvas 渲染 + 实体详情卡片 + 「重新加载」按钮），
 * 把测试里那些**写给另一版组件**的期望改成对得起现有实现的期望；
 * 没有 `.skip`、没有删用例、没有放宽断言，16 条用例的意图逐条保留。
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, fireEvent, within } from '@testing-library/react'
import KnowledgeGraph from './KnowledgeGraph'

// Mock CSS modules
vi.mock('./KnowledgeGraph.module.css', () => ({
  default: {},
}))

// Mock react-router-dom
vi.mock('react-router-dom', () => ({
  useNavigate: () => vi.fn(),
}))

// Mock API — 使用 vi.hoisted 确保在 vi.mock 提升后可用
const { mockKnowledgeGraphAPI, mockMessage } = vi.hoisted(() => {
  return {
    mockKnowledgeGraphAPI: {
      getGraph: vi.fn(),
      search: vi.fn(),
      getRelationTypes: vi.fn(),
      searchEntities: vi.fn(),
      getPath: vi.fn(),
    },
    mockMessage: {
      success: vi.fn(),
      error: vi.fn(),
      info: vi.fn(),
      warning: vi.fn(),
    },
  }
})

// 手写常量对象的 mock 会在真实 API 加方法时静默漏掉它（本文件 16 条红的根因：
// knowledgeGraphAPI.getRelationTypes 真实定义在 `src/api/knowledge.ts`，
// 而这里的 mock 只有 getGraph/search 两个键，vi.mock 又把整个 barrel 替换掉了，
// 于是组件里那次调用打成 undefined → TypeError 炸掉整棵树）。
// 改成从真实模块派生：真实导出是清单，测试需要断言的那几个再用 hoisted 实例覆盖回去 ——
// 这样 API 面增删不会再把组件调用打成 undefined，"API 加了一个方法"从此在结构上
// 不可能再产出 `not a function` 这一类整页崩。
//
// **这个循环到底做了什么，按导出种类说清（评审 R31-2，别再凭一句顺口话理解它）**：
//   - 对象型导出（`knowledgeGraphAPI`、`knowledgeAPI`、…、以及 `api` 这个 axios 实例）：
//     逐个键遍历，**是函数的键**换成 `vi.fn()` 桩，非函数属性原样保留。
//     副作用要如实写明：`api` 也被摊成了一个桩袋，它的 `.get/.post` 一律返回 emptyPayload()，
//     所以任何"从 barrel 里拿 `api` 直接用"的代码在本套件里拿到的不是真客户端。
//   - **顶层函数型导出**（`subscribeSSE` / `subscribeTaskProgress` / `connectWS`，见 `api/index.ts`）：
//     走 else 分支**原样穿透，没有被 stub** —— 组件真去调用它们时会开真的 SSE/WebSocket 句柄。
//     本组件不调它们，所以今天没有影响；但下一个用这个 mock 的文件要自己判断要不要覆盖。
//   - 桩的默认返回值是各 API 组返回形状的下确界（列表/图谱/关系类型都先给空集），
//     且**每次调用新建一份**：共用同一个对象的话，谁改了载荷就会串到别的用例上。
vi.mock('../../../api', async (importOriginal) => {
  const actual = (await importOriginal()) as Record<string, unknown>
  const stubbed: Record<string, unknown> = {}
  // 默认返回值取"各 API 组返回形状的下确界"：列表类（items/total）、图谱类
  // （nodes/edges/stats）、关系类型类（active_count/total_defined）都先给空集，
  // 组件拿到的是合法空数据而不是 undefined —— 只为让"没人断言的方法"不左右测试结果。
  // 每次调用新建一份：stub 之间共用同一个对象的话，谁改了载荷就会串到别的用例上。
  const emptyPayload = () => ({
    items: [],
    total: 0,
    nodes: [],
    edges: [],
    stats: { entities: 0, relations: 0, types: 0, orphan_entities: 0 },
    active_count: 0,
    total_defined: 0,
  })
  for (const [group, members] of Object.entries(actual)) {
    if (members && typeof members === 'object') {
      stubbed[group] = Object.fromEntries(
        Object.entries(members as Record<string, unknown>).map(([k, v]) => [
          k,
          typeof v === 'function' ? vi.fn().mockImplementation(async () => emptyPayload()) : v,
        ]),
      )
    } else {
      stubbed[group] = members
    }
  }
  return {
    ...stubbed,
    knowledgeGraphAPI: {
      ...(stubbed['knowledgeGraphAPI'] as Record<string, unknown>),
      // 断言引用的那几个必须仍是 hoisted 里的同一批实例（expect(...).toHaveBeenCalled()
      // 认的是引用，不是同名函数），所以整组覆盖而不是逐个手写键名。
      ...mockKnowledgeGraphAPI,
    },
  }
})

// Mock i18next
// 字典里**只留本套件的断言真的引用的键**（评审 R31-4/Minor #8）。
// 上一版还挂着 `searchPlaceholder`/`noData`/`nodeDetail`/`noMatch` 四条死键：它们让这份
// mock 看起来像在描述组件，实际上没有任何用例读到 —— 读代码的人会照着它推断"页面上有这些文字"，
// 而 `translations[key] || key` 的兜底又会把没列出的键渲染成原始 key，两边都不报错。
// 要加断言就同时加键；不在这里维护一份"页面文案大全"。
const mockT = (key: string) => {
  const translations: Record<string, string> = {
    'knowledge.graph.title': '知识图谱',
    'knowledge.graph.subtitle': '可视化审计知识关系',
    'knowledge.graph.settings': '设置',
    'knowledge.graph.nodeId': '节点ID',
    'knowledge.graph.nodeName': '节点名称',
    'knowledge.graph.nodeType': '节点类型',
    'knowledge.graph.regulation': '法规',
    'knowledge.graph.case': '案例',
    'knowledge.graph.subject': '主体',
    'knowledge.graph.action': '行为',
    'knowledge.graph.fund': '资金',
    'knowledge.graph.loadFailed': '加载知识图谱失败',
    'knowledge.graph.searchFailed': '搜索失败',
    'common.search': '搜索',
    'common.refresh': '刷新',
  }
  return translations[key] || key
}

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: mockT,
    i18n: { changeLanguage: vi.fn() },
  }),
}))

// Mock antd message
vi.mock('antd', async () => {
  const actual = await vi.importActual('antd')
  return {
    ...actual,
    message: mockMessage,
  }
})

// Mock PageHeader CSS
vi.mock('../../../components/common/PageHeader.module.css', () => ({
  default: { header: 'header', breadcrumb: 'breadcrumb', content: 'content', title: 'title', subtitle: 'subtitle' },
}))

// 节点/边的形状取自 `frontend/src/api/knowledge.ts` 的 GraphNode / GraphEdge / GraphData：
// 边是 src/dst/type（不是 source/target/relation），且 GraphData.stats 是必填 ——
// 组件 `setStats(data.stats)` 之后就读 stats.entities，缺了它就是拿契约外的载荷测组件。
const mockNodes = [
  { id: '1', name: '审计法', type: '法规', description: '审计工作的法律依据' },
  { id: '2', name: '某企业案例', type: '案例' },
  { id: '3', name: '张三', type: '人员' },
]

const mockEdges = [
  { src: '1', dst: '2', type: '适用', weight: 1 },
  { src: '3', dst: '2', type: '涉及', weight: 1 },
]

// stats 的数字**故意不与 mockNodes/mockEdges 的长度相同**（评审 R31-6）：
// entities=3=len(nodes)、relations=2=len(edges) 时，"统计卡显示 3"这条断言分不出
// 组件是**透传 data.stats**（`KnowledgeGraph.tsx:116`）还是在**自己数节点** ——
// 一旦后端改成"stats 与节点数不一致"（分页/抽样都会这样），这条断言就再也守不住任何东西。
const mockStats = { entities: 7, relations: 5, types: 4, orphan_entities: 1 }

const graphPayload = (nodes = mockNodes, edges = mockEdges, stats = mockStats) => ({ nodes, edges, stats })

/** 组件把节点画在 <canvas> 上（`draw()` 里 fillText），节点名不进 DOM；
 *  能确定性地让某个节点进入 DOM 的路径只有实体搜索结果 → 点击结果行 → 右侧「实体详情」卡片。 */
const selectNodeViaEntitySearch = async (name = '审计法') => {
  mockKnowledgeGraphAPI.searchEntities.mockResolvedValue({
    items: [{ id: '1', name, type: '法规', description: '审计工作的法律依据' }],
    total: 1,
    query: name,
  })
  const entityInput = screen.getByPlaceholderText('输入实体名称搜索...')
  fireEvent.change(entityInput, { target: { value: name } })
  fireEvent.keyDown(entityInput, { key: 'Enter', code: 'Enter' })
  await waitFor(() => {
    expect(screen.getByText(name)).toBeInTheDocument()
  })
  fireEvent.click(screen.getByText(name))
}

describe('KnowledgeGraph Page', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockKnowledgeGraphAPI.getGraph.mockResolvedValue(graphPayload())
    mockKnowledgeGraphAPI.search.mockResolvedValue({ nodes: [], edges: [] })
    mockKnowledgeGraphAPI.getRelationTypes.mockResolvedValue({
      items: [{ type: '适用', label: '适用', count: 2, exists: true }],
      active_count: 1,
      total_defined: 5,
    })
    mockKnowledgeGraphAPI.searchEntities.mockResolvedValue({ items: [], total: 0, query: '' })
    mockKnowledgeGraphAPI.getPath.mockResolvedValue({ src: '', dst: '', path: [], found: false, length: 0 })
  })

  describe('页面渲染', () => {
    it('应该正确渲染页面标题', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByText('知识图谱')).toBeInTheDocument()
      })
    })

    it('应该显示副标题', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByText('可视化审计知识关系')).toBeInTheDocument()
      })
    })

    it('应该显示搜索框', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByPlaceholderText('搜索实体名称或提问...')).toBeInTheDocument()
      })
    })

    it('应该显示刷新按钮', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByText('重新加载')).toBeInTheDocument()
      })
    })

    it('应该显示筛选与缩放控件', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByText('按实体类型筛选')).toBeInTheDocument()
        expect(screen.getByText('按关系类型过滤')).toBeInTheDocument()
        expect(screen.getByText('缩放: 100%')).toBeInTheDocument()
      })
    })
  })

  describe('数据获取', () => {
    it('应该在挂载时获取图谱数据', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(mockKnowledgeGraphAPI.getGraph).toHaveBeenCalled()
      })
    })

    it('应该把返回的图谱数据消费进统计卡', async () => {
      const { container } = render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(mockKnowledgeGraphAPI.getGraph).toHaveBeenCalled()
      })
      // canvas 是无条件渲染的（`KnowledgeGraph.tsx:565`），这一行只证明"渲染载体在场"，
      // **不要把它读成节点被画出来了** —— 节点画在 canvas 里，DOM 查不到（评审 R31-5）。
      // 真正有判别力的是下面这条：mockStats.entities=7 而 mockNodes 只有 3 个，
      // 显示 7 才证明组件透传的是 data.stats，显示 3 就是在自己数节点（R31-6）。
      expect(container.querySelector('canvas')).not.toBeNull()
      const entityStat = screen.getByText('实体').parentElement as HTMLElement
      await waitFor(() => {
        expect(within(entityStat).getByText('7')).toBeInTheDocument()
      })
    })

    it('应该显示类型图例', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        // 这三条打的是**图例卡**：它无条件映射组件里的 NODE_TYPE_CONFIG
        // （`KnowledgeGraph.tsx:593-598`），与 mockNodes 里放了什么类型无关 ——
        // 所以这条测的是图例在场，**不是**"节点的类型标签被正确渲染"（评审 R31-1）。
        // 真要绑定节点数据的路径在实体搜索 → 实体详情那条用例里。
        expect(screen.getByText('法规')).toBeInTheDocument()
        expect(screen.getByText('案例')).toBeInTheDocument()
        expect(screen.getByText('人员')).toBeInTheDocument()
      })
    })

    it('获取失败时应该显示错误消息', async () => {
      mockKnowledgeGraphAPI.getGraph.mockRejectedValueOnce(new Error('网络错误'))
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(mockMessage.error).toHaveBeenCalled()
      })
    })
  })

  describe('搜索功能', () => {
    it('输入搜索关键词后点击搜索应该调用搜索 API', async () => {
      const { container } = render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByPlaceholderText('搜索实体名称或提问...')).toBeInTheDocument()
      })

      const searchInput = screen.getByPlaceholderText('搜索实体名称或提问...')
      fireEvent.change(searchInput, { target: { value: '审计法' } })

      // antd Input.Search 的 enterButton 是图标（SearchOutlined），没有可访问名，
      // 所以按类名取那条搜索按钮，而不是按文本 /搜.*索/（那是上一版带中文按钮字的形状）。
      const searchButton = container.querySelector('.ant-input-search-button') as HTMLElement
      fireEvent.click(searchButton)

      await waitFor(() => {
        expect(mockKnowledgeGraphAPI.search).toHaveBeenCalledWith('审计法')
      })
    })

    it('空关键词搜索应该重新获取全部数据', async () => {
      const { container } = render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(mockKnowledgeGraphAPI.getGraph).toHaveBeenCalled()
      })

      const searchButton = container.querySelector('.ant-input-search-button') as HTMLElement
      fireEvent.click(searchButton)

      await waitFor(() => {
        // 应该再次调用 getGraph
        expect(mockKnowledgeGraphAPI.getGraph).toHaveBeenCalledTimes(2)
      })
    })

    it('搜索无结果时应该显示提示信息', async () => {
      mockKnowledgeGraphAPI.search.mockResolvedValueOnce({ nodes: [], edges: [] })
      const { container } = render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByPlaceholderText('搜索实体名称或提问...')).toBeInTheDocument()
      })

      const searchInput = screen.getByPlaceholderText('搜索实体名称或提问...')
      fireEvent.change(searchInput, { target: { value: '不存在的节点' } })

      const searchButton = container.querySelector('.ant-input-search-button') as HTMLElement
      fireEvent.click(searchButton)

      await waitFor(() => {
        expect(mockMessage.info).toHaveBeenCalled()
      })
    })
  })

  describe('节点点击', () => {
    it('点击节点应该显示详情', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(mockKnowledgeGraphAPI.getGraph).toHaveBeenCalled()
      })

      await selectNodeViaEntitySearch('审计法')

      await waitFor(() => {
        expect(screen.getByText('实体详情')).toBeInTheDocument()
      })
    })

    it('详情应该显示节点的详细信息', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(mockKnowledgeGraphAPI.getGraph).toHaveBeenCalled()
      })

      await selectNodeViaEntitySearch('审计法')

      const card = (await screen.findByText('实体详情')).closest('.ant-card') as HTMLElement
      expect(within(card).getByText('名称')).toBeInTheDocument()
      expect(within(card).getByText('类型')).toBeInTheDocument()
      expect(within(card).getByText('审计法')).toBeInTheDocument()
      expect(within(card).getByText('法规')).toBeInTheDocument()
    })
  })

  describe('空状态', () => {
    it('无数据时应该显示空状态', async () => {
      mockKnowledgeGraphAPI.getGraph.mockResolvedValueOnce(
        graphPayload([], [], { entities: 0, relations: 0, types: 0, orphan_entities: 0 }),
      )
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByText('图谱为空，请从知识库构建')).toBeInTheDocument()
      })
    })
  })

  describe('刷新功能', () => {
    it('点击刷新按钮应该重新获取图谱数据', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(mockKnowledgeGraphAPI.getGraph).toHaveBeenCalledTimes(1)
      })

      fireEvent.click(screen.getByText('重新加载'))

      await waitFor(() => {
        expect(mockKnowledgeGraphAPI.getGraph).toHaveBeenCalledTimes(2)
      })
    })
  })

  describe('mock 形状守卫', () => {
    it('真实 API 的每个方法在 mock 上都仍是函数（本任务 16 条红的复现判据）', async () => {
      const mocked = (await import('../../../api')) as Record<string, unknown>
      const actual = (await vi.importActual('../../../api')) as Record<string, unknown>
      // 守的是**全部导出组**，不只 knowledgeGraphAPI（评审 R31-3）：
      // 只圈一组的话，"补全 knowledgeGraphAPI、把 knowledgeAPI 整个删掉"的手写 mock 能同时骗过两条守卫，
      // 而本组件自己就调 `knowledgeAPI.ask`（`KnowledgeGraph.tsx:472`）—— 那正是 N91 记的隔壁文件那一族。
      // 只比"真实值是函数"的键（Minor #12）：真实模块哪天加一个非函数常量，
      // 这条守卫不该因为"它不是函数"而红。
      const groups = Object.entries(actual).filter(([, members]) => members && typeof members === 'object')
      expect(groups.length, 'barrel 里一个对象型导出组都没解析出来，守卫等于没跑').toBeGreaterThan(0)
      for (const [group, members] of groups) {
        const mockGroup = mocked[group] as Record<string, unknown> | undefined
        expect(mockGroup, `mock 里整组 ${group} 不见了`).toBeTruthy()
        for (const [key, value] of Object.entries(members as Record<string, unknown>)) {
          if (typeof value !== 'function') continue
          expect(typeof (mockGroup as Record<string, unknown>)[key], `mock ${group}.${key}`).toBe('function')
        }
      }
    })

    it('mock 覆盖的每个键都必须是真实 API 上的方法（不许凭空多一个后端没有的方法）', async () => {
      // 反向守的是 hoisted 里那几个手写键名：真实模块哪天改名/删掉这个方法，
      // mock 会留下一个真后端没有的方法，测试照样绿，但断言的是空气。
      const actual = (await vi.importActual('../../../api')) as {
        knowledgeGraphAPI: Record<string, unknown>
      }
      for (const key of Object.keys(mockKnowledgeGraphAPI)) {
        expect(typeof actual.knowledgeGraphAPI[key], `knowledgeGraphAPI.${key}`).toBe('function')
      }
    })
  })
})
