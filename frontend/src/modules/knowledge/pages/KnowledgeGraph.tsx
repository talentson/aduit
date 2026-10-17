import { useState, useEffect, useCallback, useRef, useMemo } from 'react'
import { Card, Row, Col, Input, Button, Tag, Empty, Spin, Descriptions, Statistic, Select, message, Space, Tooltip, Divider, Alert } from 'antd'
import { SearchOutlined, ReloadOutlined, ZoomInOutlined, ZoomOutOutlined, ApartmentOutlined, NodeIndexOutlined, SendOutlined, BulbOutlined, BookOutlined, LoadingOutlined, BranchesOutlined, SwapOutlined } from '@ant-design/icons'
import { knowledgeGraphAPI, knowledgeAPI, type GraphNode, type GraphEdge } from '../../../api'
import { PageHeader } from '../../../components/common'
import { useTranslation } from 'react-i18next'
import styles from './KnowledgeGraph.module.css'

// 图谱问答结果类型
interface GraphQAResult {
  question: string
  graphAnswer?: string
  graphNodes?: GraphNode[]
  kbAnswer?: string
  kbSources?: Array<{ id: string; title: string; snippet: string; score: number; category: string }>
  error?: string
  timestamp: number
}

const NODE_TYPE_CONFIG: Record<string, { color: string; label: string; radius: number }> = {
  '法规': { color: '#1890ff', label: '法规', radius: 18 },
  '案例': { color: '#52c41a', label: '案例', radius: 20 },
  '方法': { color: '#722ed1', label: '方法', radius: 16 },
  '问题': { color: '#f5222d', label: '问题', radius: 16 },
  '控制点': { color: '#fa8c16', label: '控制点', radius: 14 },
  '风险': { color: '#eb2f96', label: '风险', radius: 14 },
  '项目': { color: '#13c2c2', label: '项目', radius: 22 },
  '术语': { color: '#8c8c8c', label: '术语', radius: 10 },
  '机构': { color: '#2f54eb', label: '机构', radius: 16 },
  '人员': { color: '#a0d911', label: '人员', radius: 12 },
}

const EDGE_TYPE_CONFIG: Record<string, { color: string; label: string }> = {
  '引用': { color: '#1890ff', label: '引用' },
  '发现': { color: '#f5222d', label: '发现' },
  '涉及': { color: '#52c41a', label: '涉及' },
  '缓解自': { color: '#fa8c16', label: '缓解' },
  '适用': { color: '#722ed1', label: '适用' },
}

interface SimNode extends GraphNode {
  x: number; y: number; vx: number; vy: number
  radius: number; color: string
  fx?: number; fy?: number
}

interface SimEdge extends GraphEdge {
  source: SimNode; target: SimNode
}

export default function KnowledgeGraph() {
  const { t } = useTranslation()
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const containerRef = useRef<HTMLDivElement>(null)
  const animRef = useRef<number>(0)
  const nodesRef = useRef<SimNode[]>([])
  const edgesRef = useRef<SimEdge[]>([])
  const allNodesRef = useRef<GraphNode[]>([])
  const allEdgesRef = useRef<GraphEdge[]>([])

  const [loading, setLoading] = useState(false)
  const [searchKeyword, setSearchKeyword] = useState('')
  const [filterType, setFilterType] = useState<string>('')
  const [filterRelationTypes, setFilterRelationTypes] = useState<string[]>([])   // 关系类型过滤(多选)
  const [relationTypeOptions, setRelationTypeOptions] = useState<Array<{type: string; label: string; count: number; exists: boolean}>>([])
  const [selectedNode, setSelectedNode] = useState<SimNode | null>(null)
  const [relatedEdges, setRelatedEdges] = useState<SimEdge[]>([])
  const [stats, setStats] = useState({ entities: 0, relations: 0, types: 0, orphan_entities: 0 })
  const [zoom, setZoom] = useState(1)
  const [offset, setOffset] = useState({ x: 0, y: 0 })
  const [dragging, setDragging] = useState<SimNode | null>(null)
  const [panStart, setPanStart] = useState<{ x: number; y: number; ox: number; oy: number } | null>(null)
  const [hoveredNode, setHoveredNode] = useState<SimNode | null>(null)

  // 图谱智能问答状态
  const [graphQAQuestion, setGraphQAQuestion] = useState('')
  const [graphQALoading, setGraphQALoading] = useState(false)
  const [graphQAResult, setGraphQAResult] = useState<GraphQAResult | null>(null)

  // 实体搜索状态(独立于图谱搜索/问答)
  const [entitySearchKeyword, setEntitySearchKeyword] = useState('')
  const [entitySearchResults, setEntitySearchResults] = useState<GraphNode[]>([])
  const [entitySearchLoading, setEntitySearchLoading] = useState(false)

  // 路径查询状态
  const [pathSrc, setPathSrc] = useState<string>('')
  const [pathDst, setPathDst] = useState<string>('')
  const [pathResult, setPathResult] = useState<{ path: string[]; found: boolean; length: number } | null>(null)
  const [pathLoading, setPathLoading] = useState(false)

  const typeOptions = useMemo(() => {
    const types = new Set(allNodesRef.current.map(n => n.type))
    return Array.from(types).map(t => ({ value: t, label: NODE_TYPE_CONFIG[t]?.label || t }))
  }, [stats.entities])

  // 加载关系类型列表
  useEffect(() => {
    knowledgeGraphAPI.getRelationTypes().then(data => {
      setRelationTypeOptions(data.items || [])
    }).catch(() => message.warning('关系类型加载失败'))
  }, [])

  const fetchGraphData = useCallback(async (opts?: { type?: string; relation_types?: string[] }) => {
    setLoading(true)
    setSelectedNode(null)
    setRelatedEdges([])
    try {
      // 如果有关系类型过滤，使用第一个(或合并为逗号分隔的参数)
      const relationTypeParam = opts?.relation_types?.length ? opts.relation_types.join(',') : undefined
      const data = await knowledgeGraphAPI.getGraph({
        type: opts?.type || undefined,
        relation_type: relationTypeParam,
      })
      allNodesRef.current = data.nodes
      allEdgesRef.current = data.edges
      setStats(data.stats)
      initSimulation(data.nodes, data.edges)
    } catch {
      message.error('图谱加载失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { fetchGraphData() }, [])

  const initSimulation = useCallback((nodes: GraphNode[], edges: GraphEdge[]) => {
    const width = containerRef.current?.clientWidth || 800
    const height = containerRef.current?.clientHeight || 600
    const cx = width / 2, cy = height / 2
    const simNodes: SimNode[] = nodes.map((n, i) => {
      const angle = (i / Math.max(nodes.length, 1)) * Math.PI * 2
      const r = Math.min(width, height) * 0.25
      return {
        ...n,
        x: cx + Math.cos(angle) * r * (0.5 + Math.random() * 0.5),
        y: cy + Math.sin(angle) * r * (0.5 + Math.random() * 0.5),
        vx: 0, vy: 0,
        radius: NODE_TYPE_CONFIG[n.type]?.radius || 12,
        color: NODE_TYPE_CONFIG[n.type]?.color || '#8c8c8c',
      }
    })
    const nodeMap = new Map(simNodes.map(n => [n.id, n]))
    const simEdges: SimEdge[] = edges
      .filter(e => nodeMap.has(e.src) && nodeMap.has(e.dst))
      .map(e => ({ ...e, source: nodeMap.get(e.src)!, target: nodeMap.get(e.dst)! }))
    nodesRef.current = simNodes
    edgesRef.current = simEdges
    for (let iter = 0; iter < 200; iter++) {
      const cool = Math.max(0.05, 1 - iter / 200)
      forceStep(simNodes, simEdges, cool, width, height)
    }
    // Center the graph
    if (simNodes.length) {
      const avgX = simNodes.reduce((s, n) => s + n.x, 0) / simNodes.length
      const avgY = simNodes.reduce((s, n) => s + n.y, 0) / simNodes.length
      simNodes.forEach(n => { n.x += cx - avgX; n.y += cy - avgY })
    }
    setZoom(1)
    setOffset({ x: 0, y: 0 })
  }, [])

  const forceStep = (nodes: SimNode[], edges: SimEdge[], cool: number, w: number, h: number) => {
    const REP = 6000, ATTR = 0.004, DAMP = 0.82, CG = 0.008
    const cx = w / 2, cy = h / 2
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        const a = nodes[i]!, b = nodes[j]!
        const dx = b.x - a.x, dy = b.y - a.y
        const d = Math.sqrt(dx * dx + dy * dy) || 1
        if (d > 250) continue
        const f = REP / (d * d) * cool
        a.vx -= dx / d * f; a.vy -= dy / d * f
        b.vx += dx / d * f; b.vy += dy / d * f
      }
    }
    for (const e of edges) {
      const a = e.source, b = e.target
      const dx = b.x - a.x, dy = b.y - a.y
      const d = Math.sqrt(dx * dx + dy * dy) || 1
      const td = 100
      const f = (d - td) * ATTR * (e.weight || 1) * cool
      a.vx += dx / d * f; a.vy += dy / d * f
      b.vx -= dx / d * f; b.vy -= dy / d * f
    }
    for (const n of nodes) {
      n.vx += (cx - n.x) * CG * cool
      n.vy += (cy - n.y) * CG * cool
      n.vx *= DAMP; n.vy *= DAMP
      if (n.fx !== undefined) { n.x = n.fx; n.vx = 0 } else n.x += n.vx
      if (n.fy !== undefined) { n.y = n.fy; n.vy = 0 } else n.y += n.vy
      n.x = Math.max(40, Math.min(w - 40, n.x))
      n.y = Math.max(40, Math.min(h - 40, n.y))
    }
  }

  const draw = useCallback(() => {
    const canvas = canvasRef.current, container = containerRef.current
    if (!canvas || !container) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    const dpr = window.devicePixelRatio || 1
    const w = container.clientWidth, h = container.clientHeight
    canvas.width = w * dpr; canvas.height = h * dpr
    canvas.style.width = w + 'px'; canvas.style.height = h + 'px'
    ctx.scale(dpr, dpr)
    ctx.save()
    ctx.translate(offset.x, offset.y)
    ctx.scale(zoom, zoom)
    ctx.clearRect(-2000, -2000, w + 4000, h + 4000)

    const nodes = nodesRef.current, edges = edgesRef.current
    const selId = selectedNode?.id, hovId = hoveredNode?.id
    const highlighted = new Set<string>()
    if (selId || hovId) {
      const focus = selId || hovId
      highlighted.add(focus!)
      for (const e of edges) {
        if (e.src === focus!) highlighted.add(e.dst)
        if (e.dst === focus!) highlighted.add(e.src)
      }
    }

    // Edges
    for (const e of edges) {
      const hi = !highlighted.size || (highlighted.has(e.src) && highlighted.has(e.dst))
      ctx.beginPath()
      ctx.moveTo(e.source.x, e.source.y)
      ctx.lineTo(e.target.x, e.target.y)
      ctx.strokeStyle = hi ? (EDGE_TYPE_CONFIG[e.type]?.color || '#d9d9d9') : '#f5f5f5'
      ctx.lineWidth = hi ? Math.max(1, (e.weight || 1)) : 0.5
      ctx.globalAlpha = hi ? 0.6 : 0.15
      ctx.stroke()
    }
    ctx.globalAlpha = 1

    // Nodes
    for (const n of nodes) {
      const hi = !highlighted.size || highlighted.has(n.id)
      const isSel = n.id === selId, isHov = n.id === hovId
      ctx.globalAlpha = hi ? 1 : 0.2
      if (isSel || isHov) {
        ctx.beginPath()
        ctx.arc(n.x, n.y, n.radius + 6, 0, Math.PI * 2)
        ctx.fillStyle = n.color + '33'
        ctx.fill()
      }
      ctx.beginPath()
      ctx.arc(n.x, n.y, n.radius, 0, Math.PI * 2)
      ctx.fillStyle = n.color; ctx.fill()
      ctx.strokeStyle = isSel ? '#000' : '#fff'
      ctx.lineWidth = isSel ? 3 : 2; ctx.stroke()
      ctx.fillStyle = '#fff'
      ctx.font = `bold ${Math.max(9, n.radius * 0.6)}px -apple-system, "Microsoft YaHei", sans-serif`
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle'
      const label = n.name.length > 3 ? n.name.slice(0, 2) : n.name.slice(0, 2)
      ctx.fillText(label, n.x, n.y)
      if (hi && n.radius >= 14) {
        ctx.font = '11px -apple-system, "Microsoft YaHei", sans-serif'
        ctx.fillStyle = '#333'
        const txt = n.name.length > 8 ? n.name.slice(0, 8) + '…' : n.name
        ctx.fillText(txt, n.x, n.y + n.radius + 12)
      }
    }
    ctx.globalAlpha = 1
    ctx.restore()
  }, [zoom, offset, selectedNode, hoveredNode])

  useEffect(() => { draw() }, [draw])
  useEffect(() => {
    let run = true
    const loop = () => { if (run) { draw(); animRef.current = requestAnimationFrame(loop) } }
    animRef.current = requestAnimationFrame(loop)
    return () => { run = false; cancelAnimationFrame(animRef.current) }
  }, [draw])
  useEffect(() => {
    const onResize = () => draw()
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [draw])

  const getCanvasPos = (e: React.MouseEvent) => {
    const rect = canvasRef.current!.getBoundingClientRect()
    return { x: (e.clientX - rect.left - offset.x) / zoom, y: (e.clientY - rect.top - offset.y) / zoom }
  }

  const findNodeAt = (x: number, y: number): SimNode | null => {
    for (let i = nodesRef.current.length - 1; i >= 0; i--) {
      const n = nodesRef.current[i]
      if (!n) continue
      const dx = n.x - x, dy = n.y - y
      if (dx * dx + dy * dy <= (n.radius + 4) * (n.radius + 4)) return n
    }
    return null
  }

  const handleMouseDown = (e: React.MouseEvent) => {
    const pos = getCanvasPos(e)
    const node = findNodeAt(pos.x, pos.y)
    if (node) {
      setDragging(node)
      node.fx = node.x; node.fy = node.y
    } else {
      setPanStart({ x: e.clientX, y: e.clientY, ox: offset.x, oy: offset.y })
      setSelectedNode(null); setRelatedEdges([])
    }
  }

  const handleMouseMove = (e: React.MouseEvent) => {
    if (dragging) {
      const pos = getCanvasPos(e)
      dragging.fx = pos.x; dragging.fy = pos.y
      dragging.x = pos.x; dragging.y = pos.y
      return
    }
    if (panStart) {
      setOffset({ x: panStart.ox + (e.clientX - panStart.x), y: panStart.oy + (e.clientY - panStart.y) })
      return
    }
    const pos = getCanvasPos(e)
    const node = findNodeAt(pos.x, pos.y)
    setHoveredNode(node)
    canvasRef.current!.style.cursor = node ? 'pointer' : 'grab'
  }

  const handleMouseUp = () => {
    if (dragging) { dragging.fx = undefined; dragging.fy = undefined; setDragging(null) }
    setPanStart(null)
  }

  const handleClick = (e: React.MouseEvent) => {
    if (panStart) return
    const pos = getCanvasPos(e)
    const node = findNodeAt(pos.x, pos.y)
    setSelectedNode(node)
    if (node) {
      const rels = edgesRef.current.filter(edge => edge.src === node.id || edge.dst === node.id)
      setRelatedEdges(rels)
    } else {
      setRelatedEdges([])
    }
  }

  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault()
    const delta = e.deltaY > 0 ? 0.9 : 1.1
    const newZoom = Math.max(0.3, Math.min(3, zoom * delta))
    const rect = canvasRef.current!.getBoundingClientRect()
    const mx = e.clientX - rect.left, my = e.clientY - rect.top
    setOffset({ x: mx - (mx - offset.x) * (newZoom / zoom), y: my - (my - offset.y) * (newZoom / zoom) })
    setZoom(newZoom)
  }

  const handleSearch = async () => {
    if (!searchKeyword.trim()) { fetchGraphData(); return }
    setLoading(true)
    try {
      const result = await knowledgeGraphAPI.search(searchKeyword.trim())
      if (result.nodes?.length) {
        const nodeIds = new Set(result.nodes.map((n: GraphNode) => n.id))
        const relevantEdges = allEdgesRef.current.filter(e => nodeIds.has(e.src) || nodeIds.has(e.dst))
        initSimulation(result.nodes, relevantEdges)
        setStats({ entities: result.nodes.length, relations: relevantEdges.length, types: new Set(result.nodes.map((n: GraphNode) => n.type)).size, orphan_entities: 0 })
        message.success(result.answer || `找到 ${result.nodes.length} 个相关实体`)
      } else {
        message.info('未找到匹配的实体')
      }
    } catch {
      message.error('搜索失败')
    } finally {
      setLoading(false)
    }
  }

  const handleTypeFilter = (val: string) => {
    setFilterType(val)
    fetchGraphData({ type: val || undefined, relation_types: filterRelationTypes.length ? filterRelationTypes : undefined })
  }

  // 关系类型过滤(多选)
  const handleRelationTypeFilter = (vals: string[]) => {
    setFilterRelationTypes(vals)
    fetchGraphData({ type: filterType || undefined, relation_types: vals.length ? vals : undefined })
  }

  // 实体搜索
  const handleEntitySearch = async () => {
    const q = entitySearchKeyword.trim()
    if (!q) return
    setEntitySearchLoading(true)
    try {
      const result = await knowledgeGraphAPI.searchEntities(q)
      setEntitySearchResults(result.items || [])
      if (result.items?.length === 0) {
        message.info('未找到匹配的实体')
      }
    } catch {
      message.error('实体搜索失败')
    } finally {
      setEntitySearchLoading(false)
    }
  }

  // 点击搜索结果中的实体，跳转到图谱中
  const handleEntityClick = (node: GraphNode) => {
    // 在当前图谱中找到该节点并选中
    const simNode = nodesRef.current.find(n => n.id === node.id)
    if (simNode) {
      setSelectedNode(simNode)
      const rels = edgesRef.current.filter(e => e.src === simNode.id || e.dst === simNode.id)
      setRelatedEdges(rels)
      // 将视图移动到该节点
      const width = containerRef.current?.clientWidth || 800
      const height = containerRef.current?.clientHeight || 600
      setOffset({ x: width / 2 - simNode.x, y: height / 2 - simNode.y })
      setZoom(1.5)
    } else {
      // 节点不在当前视图中，从图谱搜索
      handleSearch()
    }
  }

  // 路径查询
  const handlePathQuery = async () => {
    const src = pathSrc.trim()
    const dst = pathDst.trim()
    if (!src || !dst) {
      message.warning('请输入起止实体名称')
      return
    }
    setPathLoading(true)
    setPathResult(null)
    try {
      // 先搜索获取实体ID
      const [srcResult, dstResult] = await Promise.all([
        knowledgeGraphAPI.searchEntities(src, { limit: 1 }),
        knowledgeGraphAPI.searchEntities(dst, { limit: 1 }),
      ])
      const srcId = srcResult.items?.[0]?.id
      const dstId = dstResult.items?.[0]?.id
      if (!srcId || !dstId) {
        message.warning('未找到指定的实体，请检查名称')
        setPathLoading(false)
        return
      }
      const result = await knowledgeGraphAPI.getPath(srcId, dstId)
      setPathResult(result)
      if (result.found) {
        message.success(`找到最短路径，经过 ${result.length} 步`)
      } else {
        message.info('未找到连接路径')
      }
    } catch {
      message.error('路径查询失败')
    } finally {
      setPathLoading(false)
    }
  }

  // 图谱智能问答：双重查询（图谱推理 + 知识检索）
  const handleGraphQA = useCallback(async () => {
    const question = graphQAQuestion.trim()
    if (!question || graphQALoading) return

    setGraphQALoading(true)
    setGraphQAResult(null)

    try {
      // 同时调用图谱搜索和知识库问答，并行执行
      const [graphResult, kbResult] = await Promise.allSettled([
        knowledgeGraphAPI.search(question),
        knowledgeAPI.ask({ question, top_k: 5 }),
      ])

      const result: GraphQAResult = {
        question,
        timestamp: Date.now(),
      }

      // 处理图谱结果
      if (graphResult.status === 'fulfilled') {
        result.graphAnswer = graphResult.value.answer
        result.graphNodes = graphResult.value.nodes
      }

      // 处理知识库结果
      if (kbResult.status === 'fulfilled') {
        const kbData = kbResult.value as any
        result.kbAnswer = kbData.answer
        result.kbSources = kbData.sources || []
      }

      // 检查是否有错误
      if (graphResult.status === 'rejected' && kbResult.status === 'rejected') {
        result.error = '查询失败，请稍后重试'
      }

      setGraphQAResult(result)
    } catch (err) {
      console.error('[知识图谱] 问答失败:', err)
      setGraphQAResult({
        question,
        error: '查询失败，请稍后重试',
        timestamp: Date.now(),
      })
    } finally {
      setGraphQALoading(false)
    }
  }, [graphQAQuestion, graphQALoading])

  // 节点类型映射（用于图谱问答实体标签）
  const getNodeTypeConfig = (type: string) => {
    return NODE_TYPE_CONFIG[type] || { color: '#8c8c8c', label: type }
  }

  const connectedNodes = useMemo(() => {
    if (!selectedNode) return []
    return relatedEdges.map(e => e.src === selectedNode.id ? e.target : e.source)
  }, [selectedNode, relatedEdges])

  return (
    <div>
      <PageHeader title={t('knowledge.graph.title')} subtitle={t('knowledge.graph.subtitle')} />
      <Row gutter={[16, 16]}>
        <Col span={18}>
          <Card size="small" style={{ marginBottom: 12 }}>
            <Space wrap>
              <Input.Search
                placeholder="搜索实体名称或提问..."
                value={searchKeyword}
                onChange={e => setSearchKeyword(e.target.value)}
                onSearch={handleSearch}
                style={{ width: 240 }}
                enterButton={<SearchOutlined />}
                allowClear
              />
              <Select
                placeholder="按实体类型筛选"
                value={filterType || undefined}
                onChange={handleTypeFilter}
                allowClear
                style={{ width: 130 }}
                options={typeOptions}
              />
              <Select
                mode="multiple"
                placeholder="按关系类型过滤"
                value={filterRelationTypes}
                onChange={handleRelationTypeFilter}
                allowClear
                style={{ minWidth: 180, maxWidth: 300 }}
                options={relationTypeOptions.filter(r => r.exists).map(r => ({ value: r.type, label: `${r.label} (${r.count})` }))}
                maxTagCount={2}
                maxTagPlaceholder={(omitted) => `+${omitted.length}`}
              />
              <Button icon={<ReloadOutlined />} onClick={() => { setFilterType(''); setFilterRelationTypes([]); fetchGraphData() }}>重新加载</Button>
              <Button icon={<ZoomInOutlined />} onClick={() => setZoom(z => Math.min(3, z * 1.2))} />
              <Button icon={<ZoomOutOutlined />} onClick={() => setZoom(z => Math.max(0.3, z * 0.85))} />
              <span style={{ color: '#999', fontSize: 12 }}>缩放: {Math.round(zoom * 100)}%</span>
            </Space>
          </Card>
          <Card styles={{ body: { padding: 0 } }}>
            <div ref={containerRef} style={{ width: '100%', height: 'calc(100vh - 280px)', minHeight: 500, position: 'relative' }}>
              <Spin spinning={loading} style={{ position: 'absolute', top: '50%', left: '50%', zIndex: 10 }}>
                <canvas
                  ref={canvasRef}
                  onMouseDown={handleMouseDown}
                  onMouseMove={handleMouseMove}
                  onMouseUp={handleMouseUp}
                  onMouseLeave={handleMouseUp}
                  onClick={handleClick}
                  onWheel={handleWheel}
                  style={{ display: 'block', cursor: 'grab' }}
                />
              </Spin>
              {stats.entities === 0 && !loading && (
                <div style={{ position: 'absolute', top: '50%', left: '50%', transform: 'translate(-50%,-50%)' }}>
                  <Empty description="图谱为空，请从知识库构建" />
                </div>
              )}
            </div>
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small" style={{ marginBottom: 12 }}>
            <Row gutter={8}>
              <Col span={12}><Statistic title="实体" value={stats.entities} /></Col>
              <Col span={12}><Statistic title="关系" value={stats.relations} /></Col>
              <Col span={12}><Statistic title="类型" value={stats.types} /></Col>
              <Col span={12}><Statistic title="孤立节点" value={stats.orphan_entities} valueStyle={{ color: stats.orphan_entities > 0 ? '#f5222d' : '#52c41a' }} /></Col>
            </Row>
          </Card>
          <Card size="small" title={<><ApartmentOutlined /> 图例</>} style={{ marginBottom: 12 }}>
            <Space wrap size={[8, 6]}>
              {Object.entries(NODE_TYPE_CONFIG).map(([k, v]) => (
                <Tag key={k} color={v.color} style={{ margin: 0 }}>{v.label}</Tag>
              ))}
            </Space>
            <Divider style={{ margin: '8px 0' }} />
            <Space wrap size={[8, 4]}>
              {Object.entries(EDGE_TYPE_CONFIG).map(([k, v]) => (
                <span key={k} style={{ fontSize: 12 }}>
                  <span style={{ display: 'inline-block', width: 20, height: 2, background: v.color, verticalAlign: 'middle', marginRight: 4 }} />{v.label}
                </span>
              ))}
            </Space>
          </Card>
          {selectedNode ? (
            <Card size="small" title="实体详情" style={{ marginBottom: 12 }}>
              <Descriptions column={1} size="small">
                <Descriptions.Item label="名称">{selectedNode.name}</Descriptions.Item>
                <Descriptions.Item label="类型">
                  <Tag color={selectedNode.color}>{NODE_TYPE_CONFIG[selectedNode.type]?.label || selectedNode.type}</Tag>
                </Descriptions.Item>
                {selectedNode.description && (
                  <Descriptions.Item label="描述">
                    <div style={{ maxHeight: 80, overflow: 'auto', fontSize: 12 }}>{selectedNode.description}</div>
                  </Descriptions.Item>
                )}
                {selectedNode.attributes?.domain && (
                  <Descriptions.Item label="领域">{selectedNode.attributes.domain}</Descriptions.Item>
                )}
                {selectedNode.attributes?.tags && (
                  <Descriptions.Item label="标签">
                    <Space wrap size={4}>
                      {selectedNode.attributes.tags.split(/[,，]/).map((t: string) => (
                        <Tag key={t} style={{ margin: 0 }}>{t.trim()}</Tag>
                      ))}
                    </Space>
                  </Descriptions.Item>
                )}
              </Descriptions>
              <Divider style={{ margin: '8px 0' }} />
              <div style={{ fontSize: 12, color: '#666', marginBottom: 4 }}>关联实体 ({connectedNodes.length})</div>
              <div style={{ maxHeight: 200, overflow: 'auto' }}>
                {relatedEdges.map((rel, i) => {
                  const other = rel.src === selectedNode.id ? rel.target : rel.source
                  const direction = rel.src === selectedNode.id ? '→' : '←'
                  return (
                    <Tooltip key={i} title={other.description || ''}>
                      <div style={{ padding: '4px 0', borderBottom: '1px solid #f5f5f5', cursor: 'pointer', fontSize: 12 }}
                           onClick={() => { setSelectedNode(other); setRelatedEdges(edgesRef.current.filter(e => e.src === other.id || e.dst === other.id)) }}>
                        <Tag color={EDGE_TYPE_CONFIG[rel.type]?.color} style={{ marginRight: 4, fontSize: 10 }}>{direction}{rel.type}</Tag>
                        <span style={{ color: other.color }}>{other.name}</span>
                      </div>
                    </Tooltip>
                  )
                })}
                {relatedEdges.length === 0 && <div style={{ color: '#999', fontSize: 12 }}>无关联实体</div>}
              </div>
            </Card>
          ) : (
            <Card size="small" style={{ marginBottom: 12 }}>
              <div style={{ textAlign: 'center', color: '#999', padding: '20px 0', fontSize: 13 }}>
                <NodeIndexOutlined style={{ fontSize: 32, display: 'block', marginBottom: 8 }} />
                点击节点查看详情
              </div>
            </Card>
          )}

          {/* 实体搜索面板 */}
          <Card
            size="small"
            title={
              <div className={styles.graphQaTitle}>
                <SearchOutlined style={{ color: '#1890ff' }} />
                实体搜索
              </div>
            }
            style={{ marginBottom: 12 }}
          >
            <div className={styles.graphQaInput}>
              <Input
                placeholder="输入实体名称搜索..."
                value={entitySearchKeyword}
                onChange={(e) => setEntitySearchKeyword(e.target.value)}
                onPressEnter={handleEntitySearch}
                disabled={entitySearchLoading}
                allowClear
              />
              <Button
                type="primary"
                icon={<SearchOutlined />}
                onClick={handleEntitySearch}
                loading={entitySearchLoading}
                disabled={!entitySearchKeyword.trim()}
              />
            </div>
            {entitySearchResults.length > 0 && (
              <div style={{ maxHeight: 150, overflow: 'auto' }}>
                {entitySearchResults.map((node) => {
                  const config = NODE_TYPE_CONFIG[node.type] || { color: '#8c8c8c', label: node.type }
                  return (
                    <Tooltip key={node.id} title={node.description || ''}>
                      <div
                        style={{ padding: '4px 8px', borderBottom: '1px solid #f5f5f5', cursor: 'pointer', fontSize: 12 }}
                        onClick={() => handleEntityClick(node)}
                      >
                        <Tag color={config.color} style={{ marginRight: 4, fontSize: 10 }}>{config.label}</Tag>
                        <span>{node.name}</span>
                      </div>
                    </Tooltip>
                  )
                })}
              </div>
            )}
          </Card>

          {/* 路径查询面板 */}
          <Card
            size="small"
            title={
              <div className={styles.graphQaTitle}>
                <BranchesOutlined style={{ color: '#722ed1' }} />
                路径查询
              </div>
            }
            style={{ marginBottom: 12 }}
          >
            <div style={{ marginBottom: 8 }}>
              <Input
                placeholder="起始实体名称"
                value={pathSrc}
                onChange={(e) => setPathSrc(e.target.value)}
                size="small"
                allowClear
                prefix={<span style={{ color: '#52c41a', fontSize: 12 }}>起</span>}
              />
            </div>
            <div style={{ textAlign: 'center', marginBottom: 8 }}>
              <SwapOutlined style={{ color: '#999' }} />
            </div>
            <div style={{ marginBottom: 8 }}>
              <Input
                placeholder="目标实体名称"
                value={pathDst}
                onChange={(e) => setPathDst(e.target.value)}
                size="small"
                allowClear
                prefix={<span style={{ color: '#f5222d', fontSize: 12 }}>终</span>}
              />
            </div>
            <Button
              type="primary"
              icon={<BranchesOutlined />}
              onClick={handlePathQuery}
              loading={pathLoading}
              disabled={!pathSrc.trim() || !pathDst.trim()}
              size="small"
              block
            >
              查询最短路径
            </Button>
            {pathResult && (
              <div style={{ marginTop: 8, fontSize: 12 }}>
                {pathResult.found ? (
                  <Alert
                    type="success"
                    message={`最短路径: ${pathResult.length} 步`}
                    description={
                      <div style={{ maxHeight: 100, overflow: 'auto', fontSize: 12 }}>
                        {pathResult.path.map((id, idx) => {
                          const node = allNodesRef.current.find(n => n.id === id)
                          const name = node?.name || id
                          return (
                            <span key={idx}>
                              <span
                                style={{ color: NODE_TYPE_CONFIG[node?.type || '']?.color || '#1890ff', cursor: 'pointer' }}
                                onClick={() => node && handleEntityClick(node)}
                              >
                                {name}
                              </span>
                              {idx < pathResult.path.length - 1 && <span style={{ color: '#999', margin: '0 4px' }}>→</span>}
                            </span>
                          )
                        })}
                      </div>
                    }
                    showIcon
                  />
                ) : (
                  <Alert type="info" message="未找到连接路径" description="两个实体之间可能没有直接或间接关系" showIcon />
                )}
              </div>
            )}
          </Card>

          {/* 图谱智能问答面板 */}
          <Card
            size="small"
            title={
              <div className={styles.graphQaTitle}>
                <BulbOutlined style={{ color: '#722ed1' }} />
                图谱智能问答
              </div>
            }
          >
            <div className={styles.graphQaPanel}>
              {/* 问题输入 */}
              <div className={styles.graphQaInput}>
                <Input
                  placeholder="输入问题，同时查询图谱和知识库..."
                  value={graphQAQuestion}
                  onChange={(e) => setGraphQAQuestion(e.target.value)}
                  onPressEnter={handleGraphQA}
                  disabled={graphQALoading}
                  allowClear
                />
                <Button
                  type="primary"
                  icon={<SendOutlined />}
                  onClick={handleGraphQA}
                  loading={graphQALoading}
                  disabled={!graphQAQuestion.trim()}
                />
              </div>

              {/* 查询结果 */}
              <div className={styles.graphQaResult}>
                {graphQALoading && (
                  <div className={styles.graphQaLoading}>
                    <LoadingOutlined />
                    正在查询图谱和知识库...
                  </div>
                )}

                {graphQAResult?.error && (
                  <div className={styles.graphQaError}>
                    {graphQAResult.error}
                  </div>
                )}

                {graphQAResult && !graphQAResult.error && (
                  <>
                    {/* 图谱推理答案 */}
                    {(graphQAResult.graphAnswer || (graphQAResult.graphNodes && graphQAResult.graphNodes.length > 0)) && (
                      <div className={`${styles.graphQaAnswer} ${styles.graphQaAnswerGraph}`}>
                        <div className={styles.graphQaAnswerLabel}>
                          <ApartmentOutlined style={{ color: '#1890ff' }} />
                          <span style={{ color: '#1890ff' }}>图谱推理答案</span>
                        </div>
                        {graphQAResult.graphAnswer ? (
                          <div className={styles.graphQaAnswerContent}>
                            {graphQAResult.graphAnswer}
                          </div>
                        ) : (
                          <div className={styles.graphQaAnswerContent} style={{ color: '#666' }}>
                            已找到相关图谱实体，请查看下方关联实体。
                          </div>
                        )}
                        {graphQAResult.graphNodes && graphQAResult.graphNodes.length > 0 && (
                          <div className={styles.graphQaEntities}>
                            <div className={styles.graphQaEntitiesTitle}>相关实体：</div>
                            <Space wrap size={[4, 4]}>
                              {graphQAResult.graphNodes.slice(0, 10).map((node) => {
                                const nodeConfig = getNodeTypeConfig(node.type)
                                return (
                                  <Tag
                                    key={node.id}
                                    color={nodeConfig.color}
                                    className={styles.graphQaEntityTag}
                                  >
                                    {node.name}
                                  </Tag>
                                )
                              })}
                              {graphQAResult.graphNodes.length > 10 && (
                                <Tag style={{ margin: 0 }}>+{graphQAResult.graphNodes.length - 10}</Tag>
                              )}
                            </Space>
                          </div>
                        )}
                      </div>
                    )}

                    {/* 知识检索答案 */}
                    {graphQAResult.kbAnswer && (
                      <div className={`${styles.graphQaAnswer} ${styles.graphQaAnswerKb}`}>
                        <div className={styles.graphQaAnswerLabel}>
                          <BookOutlined style={{ color: '#52c41a' }} />
                          <span style={{ color: '#52c41a' }}>知识检索答案</span>
                        </div>
                        <div className={styles.graphQaAnswerContent}>
                          {graphQAResult.kbAnswer}
                        </div>
                        {graphQAResult.kbSources && graphQAResult.kbSources.length > 0 && (
                          <div className={styles.graphQaSources}>
                            <div className={styles.graphQaEntitiesTitle}>参考来源：</div>
                            {graphQAResult.kbSources.slice(0, 3).map((source, idx) => (
                              <div key={idx} className={styles.graphQaSourceItem}>
                                <Tag color="blue" style={{ marginRight: 4, fontSize: 10 }}>
                                  {source.category}
                                </Tag>
                                {source.title}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}

                    {/* 无结果提示 */}
                    {!graphQAResult.graphAnswer && !graphQAResult.kbAnswer &&
                     (!graphQAResult.graphNodes || graphQAResult.graphNodes.length === 0) && (
                      <div style={{ textAlign: 'center', color: '#999', padding: '20px 0', fontSize: 13 }}>
                        未找到相关答案，请尝试换个问题
                      </div>
                    )}
                  </>
                )}
              </div>
            </div>
          </Card>
        </Col>
      </Row>
    </div>
  )
}
