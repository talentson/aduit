/**
 * KnowledgeGraph 页面测试 - Round 105
 * 测试目标：知识图谱页面的渲染、搜索、节点点击等核心功能
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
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
    },
    mockMessage: {
      success: vi.fn(),
      error: vi.fn(),
      info: vi.fn(),
    },
  }
})

vi.mock('../../../api', () => ({
  knowledgeGraphAPI: mockKnowledgeGraphAPI,
}))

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

const mockNodes = [
  { id: '1', name: '审计法', type: '法规', properties: { year: '2021' } },
  { id: '2', name: '某企业案例', type: '案例', properties: { industry: '制造业' } },
  { id: '3', name: '张三', type: '主体', properties: { role: '审计员' } },
]

const mockEdges = [
  { source: '1', target: '2', relation: '适用于' },
  { source: '3', target: '2', relation: '负责' },
]

describe('KnowledgeGraph Page', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockKnowledgeGraphAPI.getGraph.mockResolvedValue({ nodes: mockNodes, edges: mockEdges })
    mockKnowledgeGraphAPI.search.mockResolvedValue({ nodes: [], edges: [] })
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
        expect(screen.getByPlaceholderText('搜索节点...')).toBeInTheDocument()
      })
    })

    it('应该显示刷新按钮', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByText('刷新')).toBeInTheDocument()
      })
    })

    it('应该显示设置按钮', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByText('设置')).toBeInTheDocument()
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
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByText('审计法')).toBeInTheDocument()
        expect(screen.getByText('某企业案例')).toBeInTheDocument()
        expect(screen.getByText('张三')).toBeInTheDocument()
      })
    })

    it('应该显示节点类型标签', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByText('法规')).toBeInTheDocument()
        expect(screen.getByText('案例')).toBeInTheDocument()
        expect(screen.getByText('主体')).toBeInTheDocument()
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
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByPlaceholderText('搜索节点...')).toBeInTheDocument()
      })

      const searchInput = screen.getByPlaceholderText('搜索节点...')
      fireEvent.change(searchInput, { target: { value: '审计法' } })

      // 点击搜索按钮 - antd Input.Search 的按钮文本中间有空格
      const searchButton = screen.getByRole('button', { name: /搜.*索/ })
      fireEvent.click(searchButton)

      await waitFor(() => {
        expect(mockKnowledgeGraphAPI.search).toHaveBeenCalledWith('审计法')
      })
    })

    it('空关键词搜索应该重新获取全部数据', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(mockKnowledgeGraphAPI.getGraph).toHaveBeenCalled()
      })

      // 直接点击搜索按钮（不输入关键词）- antd Input.Search 的按钮文本中间有空格
      const searchButton = screen.getByRole('button', { name: /搜.*索/ })
      fireEvent.click(searchButton)

      await waitFor(() => {
        // 应该再次调用 getGraph
        expect(mockKnowledgeGraphAPI.getGraph).toHaveBeenCalledTimes(2)
      })
    })

    it('搜索无结果时应该显示提示信息', async () => {
      mockKnowledgeGraphAPI.search.mockResolvedValueOnce({ nodes: [], edges: [] })
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByPlaceholderText('搜索节点...')).toBeInTheDocument()
      })

      const searchInput = screen.getByPlaceholderText('搜索节点...')
      fireEvent.change(searchInput, { target: { value: '不存在的节点' } })

      const searchButton = screen.getByRole('button', { name: /搜.*索/ })
      fireEvent.click(searchButton)

      await waitFor(() => {
        expect(mockMessage.info).toHaveBeenCalled()
      })
    })
  })

  describe('节点点击', () => {
    it('点击节点应该显示详情模态框', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByText('审计法')).toBeInTheDocument()
      })

      fireEvent.click(screen.getByText('审计法'))

      await waitFor(() => {
        expect(screen.getByText('节点详情')).toBeInTheDocument()
      })
    })

    it('模态框应该显示节点详细信息', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByText('审计法')).toBeInTheDocument()
      })

      fireEvent.click(screen.getByText('审计法'))

      await waitFor(() => {
        expect(screen.getByText('节点ID')).toBeInTheDocument()
        expect(screen.getByText('节点名称')).toBeInTheDocument()
        expect(screen.getByText('节点类型')).toBeInTheDocument()
      })
    })
  })

  describe('空状态', () => {
    it('无数据时应该显示空状态', async () => {
      mockKnowledgeGraphAPI.getGraph.mockResolvedValueOnce({ nodes: [], edges: [] })
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(screen.getByText('暂无数据')).toBeInTheDocument()
      })
    })
  })

  describe('刷新功能', () => {
    it('点击刷新按钮应该重新获取图谱数据', async () => {
      render(<KnowledgeGraph />)
      await waitFor(() => {
        expect(mockKnowledgeGraphAPI.getGraph).toHaveBeenCalledTimes(1)
      })

      fireEvent.click(screen.getByText('刷新'))

      await waitFor(() => {
        expect(mockKnowledgeGraphAPI.getGraph).toHaveBeenCalledTimes(2)
      })
    })
  })
})
