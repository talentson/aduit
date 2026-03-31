import { useState } from 'react'
import {
  Card,
  Table,
  Button,
  Space,
  Tag,
  Modal,
  message,
  Typography,
  Row,
  Col,
  Upload,
  Statistic,
  Progress,
  Alert,
} from 'antd'
import {
  UploadOutlined,
  FileExcelOutlined,
  WarningOutlined,
  DollarOutlined,
  SyncOutlined,
} from '@ant-design/icons'
import { bankFlowAPI } from '../services/api'

const { Title, Text } = Typography

interface Transaction {
  id: string
  date: string
  description: string
  amount: number
  category: string
  is_anomaly: boolean
}

function BankFlow() {
  const [loading, setLoading] = useState(false)
  const [uploadLoading, setUploadLoading] = useState(false)
  const [transactions, setTransactions] = useState<Transaction[]>([])
  const [summary, setSummary] = useState({
    total_count: 0,
    total_amount: 0,
    anomaly_count: 0,
    income: 0,
    expense: 0,
  })

  const handleUpload = async (file: File) => {
    setUploadLoading(true)
    try {
      // 先上传文件
      await bankFlowAPI.upload(file)
      message.success('上传成功，开始分析...')
      
      // 分析文件
      await bankFlowAPI.analyze(file)
      message.success('分析完成')
      
      // 获取异常交易
      const anomaliesResponse = await bankFlowAPI.getAnomalies()
      const anomalies = anomaliesResponse.data?.data || anomaliesResponse.data || []
      
      // 获取统计信息
      const statsResponse = await bankFlowAPI.getStats()
      const stats = statsResponse.data?.data || statsResponse.data || {}
      
      // 转换为前端需要的格式
      const transformedTransactions = Array.isArray(anomalies) ? anomalies.map((item: any, index: number) => ({
        id: String(index + 1),
        date: item.transaction_date || '',
        description: item.transaction_summary || item.counterparty_name || '未知交易',
        amount: item.amount,
        category: item.amount >= 0 ? '收入' : '支出',
        is_anomaly: true
      })) : []
      
      setTransactions(transformedTransactions)
      setSummary({
        total_count: stats.total_transactions || 0,
        total_amount: stats.total_amount || 0,
        anomaly_count: anomalies.length,
        income: 0, // 可以从API获取
        expense: 0, // 可以从API获取
      })
    } catch (error) {
      message.error('上传或分析失败')
      console.error('Error:', error)
    } finally {
      setUploadLoading(false)
    }
    return false // 阻止默认上传
  }

  const columns = [
    {
      title: '日期',
      dataIndex: 'date',
      key: 'date',
      width: 120,
    },
    {
      title: '摘要',
      dataIndex: 'description',
      key: 'description',
    },
    {
      title: '金额',
      dataIndex: 'amount',
      key: 'amount',
      render: (amount: number) => (
        <Text style={{ color: amount >= 0 ? '#52c41a' : '#f5222d' }}>
          {amount >= 0 ? '+' : ''}{amount.toLocaleString()}
        </Text>
      ),
    },
    {
      title: '分类',
      dataIndex: 'category',
      key: 'category',
      render: (category: string) => (
        <Tag color={category === '收入' ? 'green' : 'red'}>{category}</Tag>
      ),
    },
    {
      title: '异常',
      dataIndex: 'is_anomaly',
      key: 'is_anomaly',
      render: (isAnomaly: boolean) =>
        isAnomaly ? (
          <Tag color="error" icon={<WarningOutlined />}>异常</Tag>
        ) : (
          <Tag>正常</Tag>
        ),
    },
  ]

  const anomalyTransactions = transactions.filter((t) => t.is_anomaly)

  return (
    <div className="fade-in">
      <Title level={3} style={{ marginBottom: 24 }}>银行流水分析</Title>

      <Row gutter={16} style={{ marginBottom: 24 }}>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="交易笔数"
              value={summary.total_count}
              prefix={<FileExcelOutlined />}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="总交易额"
              value={summary.total_amount}
              prefix={<DollarOutlined />}
              formatter={(value) => `¥ ${Number(value).toLocaleString()}`}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="总收入"
              value={summary.income}
              valueStyle={{ color: '#52c41a' }}
              prefix="+"
              formatter={(value) => `¥ ${Number(value).toLocaleString()}`}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card>
            <Statistic
              title="异常交易"
              value={summary.anomaly_count}
              valueStyle={{ color: '#f5222d' }}
              prefix={<WarningOutlined />}
            />
          </Card>
        </Col>
      </Row>

      <Card
        title="上传银行流水"
        extra={
          <Upload
            accept=".xlsx,.xls,.csv"
            showUploadList={false}
            beforeUpload={handleUpload}
          >
            <Button type="primary" icon={<UploadOutlined />} loading={uploadLoading}>
              上传文件
            </Button>
          </Upload>
        }
      >
        {anomalyTransactions.length > 0 && (
          <Alert
            message="发现异常交易"
            description={`检测到 ${anomalyTransactions.length} 笔异常交易，请重点关注。`}
            type="warning"
            showIcon
            icon={<WarningOutlined />}
            style={{ marginBottom: 16 }}
          />
        )}

        <Table
          columns={columns}
          dataSource={transactions}
          rowKey="id"
          loading={loading}
          pagination={{ pageSize: 10 }}
          summary={(pageData) => {
            const total = pageData.reduce((sum, record) => sum + record.amount, 0)
            return (
              <Table.Summary>
                <Table.Summary.Row>
                  <Table.Summary.Cell index={0} colSpan={2}>
                    <strong>本页合计</strong>
                  </Table.Summary.Cell>
                  <Table.Summary.Cell index={2}>
                    <Text style={{ color: total >= 0 ? '#52c41a' : '#f5222d', fontWeight: 600 }}>
                      {total >= 0 ? '+' : ''}{total.toLocaleString()}
                    </Text>
                  </Table.Summary.Cell>
                </Table.Summary.Row>
              </Table.Summary>
            )
          }}
        />
      </Card>
    </div>
  )
}

export default BankFlow
