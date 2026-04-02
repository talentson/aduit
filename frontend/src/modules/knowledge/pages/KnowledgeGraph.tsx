import { useState, useEffect, useCallback } from 'react'
import {
  Card,
  Row,
  Col,
  Input,
  Button,
  Space,
  Tag,
  Modal,
  Descriptions,
  message,
  Spin,
  Empty,
  Typography,
} from 'antd'
import {
  SearchOutlined,
  ReloadOutlined,
  SettingOutlined,
} from '@ant-design/icons'
import { knowledgeGraphAPI } from '../../../api'
import { PageHeader } from '../../../components/common'
import styles from './KnowledgeGraph.module.css'

const { Text } = Typography

interface GraphNode {
  id: string
  name: string
  type: string
  properties?: Record<string, unknown>
}

interface GraphEdge {
  id: string
  source: string
  target: string
  type: string
}

interface GraphData {
  nodes: GraphNode[]
  edges: GraphEdge[]
}

const NODE_TYPE_COLORS: Record<string, string> = {
  '法规': 'blue',
  '案例': 'green',
  '主体': 'orange',
  '行为': 'red',
  '资金': 'purple',
  'default': 'default',
}

function KnowledgeGraph() {
  const [loading, setLoading] = useState(false)
  const [graphData, setGraphData] = useState<GraphData>({ nodes: [], edges: [] })
  const [searchKeyword, setSearchKeyword] = useState('')
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null)
  const [nodeDetailVisible, setNodeDetailVisible] = useState(false)

  useEffect(() => {
    fetchGraphData()
  }, [])

  const fetchGraphData = useCallback(async () => {
    setLoading(true)
    try {
      const response = await knowledgeGraphAPI.getGraph()
      const data = response.data?.data || { nodes: [], edges: [] }
      setGraphData(data)
    } catch {
      message.error('加载知识图谱失败')
      setGraphData({ nodes: [], edges: [] })
    } finally {
      setLoading(false)
    }
  }, [])

  const handleSearch = async () => {
    if (!searchKeyword.trim()) {
      fetchGraphData()
      return
    }
    setLoading(true)
    try {
      const response = await knowledgeGraphAPI.searchNodes(searchKeyword)
      const nodes = response.data?.data || []
      if (Array.isArray(nodes) && nodes.length > 0) {
        setGraphData((prev) => ({ ...prev, nodes }))
      } else {
        message.info('未找到匹配节点')
      }
    } catch {
      message.error('搜索失败')
    } finally {
      setLoading(false)
    }
  }

  const handleNodeClick = (node: GraphNode) => {
    setSelectedNode(node)
    setNodeDetailVisible(true)
  }

  const stats = graphData.nodes.reduce<Record<string, number>>((acc, node) => {
    acc[node.type] = (acc[node.type] || 0) + 1
    return acc
  }, {})

  return (
    <div className={styles.container}>
      <PageHeader
        title="知识图谱"
        subtitle="可视化展示法规、案例、主体、行为等实体关系"
        extra={
          <Space>
            <Button icon={<SettingOutlined />}>图谱设置</Button>
            <Button icon={<ReloadOutlined />} onClick={fetchGraphData}>
              刷新
            </Button>
          </Space>
        }
      />

      <Card className={styles.filterCard}>
        <Space>
          <Input
            placeholder="搜索图谱节点..."
            prefix={<SearchOutlined />}
            value={searchKeyword}
            onChange={(e) => setSearchKeyword(e.target.value)}
            onPressEnter={handleSearch}
            style={{ width: 300 }}
            allowClear
          />
          <Button type="primary" icon={<SearchOutlined />} onClick={handleSearch}>
            搜索
          </Button>
        </Space>
      </Card>

      <Row gutter={[16, 16]} className={styles.statsRow}>
        {Object.entries(stats).map(([type, count]) => (
          <Col key={type} span={4}>
            <Tag color={NODE_TYPE_COLORS[type] || 'default'} style={{ fontSize: 14, padding: '4px 12px' }}>
              {type}: {count}
            </Tag>
          </Col>
        ))}
      </Row>

      <Card className={styles.graphCard}>
        {loading ? (
          <div className={styles.centerContent}>
            <Spin size="large" tip="加载知识图谱..." />
          </div>
        ) : graphData.nodes.length === 0 ? (
          <Empty description="暂无图谱数据" />
        ) : (
          <div className={styles.nodeGrid}>
            {graphData.nodes.map((node) => (
              <Card
                key={node.id}
                hoverable
                size="small"
                className={styles.nodeCard}
                onClick={() => handleNodeClick(node)}
              >
                <Space direction="vertical" style={{ width: '100%' }}>
                  <Text strong ellipsis>{node.name}</Text>
                  <Tag color={NODE_TYPE_COLORS[node.type] || 'default'}>{node.type}</Tag>
                  {node.properties && Object.keys(node.properties).length > 0 && (
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      {Object.keys(node.properties).length} 个属性
                    </Text>
                  )}
                </Space>
              </Card>
            ))}
          </div>
        )}
      </Card>

      <Modal
        title="节点详情"
        open={nodeDetailVisible}
        onCancel={() => setNodeDetailVisible(false)}
        footer={[
          <Button key="close" onClick={() => setNodeDetailVisible(false)}>
            关闭
          </Button>,
        ]}
        width={600}
      >
        {selectedNode && (
          <Descriptions bordered column={1}>
            <Descriptions.Item label="ID">{selectedNode.id}</Descriptions.Item>
            <Descriptions.Item label="名称">{selectedNode.name}</Descriptions.Item>
            <Descriptions.Item label="类型">
              <Tag color={NODE_TYPE_COLORS[selectedNode.type] || 'default'}>
                {selectedNode.type}
              </Tag>
            </Descriptions.Item>
            {selectedNode.properties &&
              Object.entries(selectedNode.properties).map(([key, value]) => (
                <Descriptions.Item key={key} label={key}>
                  {typeof value === 'object' ? JSON.stringify(value) : String(value)}
                </Descriptions.Item>
              ))}
          </Descriptions>
        )}
      </Modal>
    </div>
  )
}

export default KnowledgeGraph
