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
// knowledgeGraphAPI.getRelationTypes 真实存在于 src/api/knowledge.ts:270，
// 而这里的 mock 只有 getGraph/search 两个键，vi.mock 又把整个 barrel 替换掉了，
// 于是组件 KnowledgeGraph.tsx:98 那次调用打成 undefined → TypeError 炸掉整棵树）。
// 改成从真实模块派生：真实导出里每个函数都得到一个 vi.fn() stub，测试需要断言的那几个
// 再用 hoisted mock 覆盖回去 —— 这样 API 面增删不会再把组件调用打成 undefined，
// "API 加了一个方法"从此在结构上不可能再产出 `not a function` 这一类整页崩。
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
const mockT = (key: string) => {
  const translations: Record<string, string> = {
    'knowledge.graph.title': '知识图谱',
    'knowledge.graph.subtitle': '可视化审计知识关系',
    'knowledge.graph.settings': '设置',
    'knowledge.graph.searchPlaceholder': '搜索节点...',
    'knowledge.graph.noData': '暂无数据',
    'knowledge.graph.nodeDetail': '节点详情',
    'knowledge.graph.nodeId': '节点ID',
    'knowledge.graph.nodeName': '节点名称',
    'knowledge.graph.nodeType': '节点类型',
    'knowledge.graph.regulation': '法规',
    'knowledge.graph.case': '案例',
    'knowledge.graph.subject': '主体',
    'knowledge.graph.action': '行为',
    'knowledge.graph.fund': '资金',
    'knowledge.graph.loadFailed': '加载知识图谱失败',
    'knowledge.graph.noMatch': '未找到匹配的节点',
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

const mockStats = { entities: 3, relations: 2, types: 3, orphan_entities: 0 }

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

    it('应该正确渲染节点', async () => {
      const { container } = render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(mockKnowledgeGraphAPI.getGraph).toHaveBeenCalled()
      })
      // 节点画在 canvas 上，DOM 里查不到节点名 —— 可核对的是渲染载体在场，
      // 以及返回的 nodes 真的进了统计（实体数 3），说明数据被组件消费了。
      expect(container.querySelector('canvas')).not.toBeNull()
      const entityStat = screen.getByText('实体').parentElement as HTMLElement
      await waitFor(() => {
        expect(within(entityStat).getByText('3')).toBeInTheDocument()
      })
    })

    it('应该显示节点类型标签', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        // 类型图例来自组件里的 NODE_TYPE_CONFIG，mockNodes 的三个类型都在图例内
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
      const mocked = (await import('../../../api')) as {
        knowledgeGraphAPI: Record<string, unknown>
      }
      const actual = (await vi.importActual('../../../api')) as {
        knowledgeGraphAPI: Record<string, unknown>
      }
      // 正向：真实模块是清单，清单上每个函数都得在 mock 上有一个函数 ——
      // 这条红了就说明有人又把手写常量对象塞回来了（getRelationTypes 那次就是这么崩的）。
      for (const key of Object.keys(actual.knowledgeGraphAPI)) {
        expect(typeof actual.knowledgeGraphAPI[key], `真实 knowledgeGraphAPI.${key}`).toBe('function')
        expect(typeof mocked.knowledgeGraphAPI[key], `mock knowledgeGraphAPI.${key}`).toBe('function')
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
