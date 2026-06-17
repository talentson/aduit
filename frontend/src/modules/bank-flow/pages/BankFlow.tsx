import { useState } from 'react'
import {
  Card,
  Table,
  Button,
  Tag,
  message,
  Typography,
  Row,
  Col,
  Upload,
  Alert,
} from 'antd'
import {
  UploadOutlined,
  FileExcelOutlined,
  WarningOutlined,
  DollarOutlined,
} from '@ant-design/icons'
import { bankFlowAPI } from '../../../api'
import { PageHeader, DataTable, MetricCard, PageSkeleton } from '../../../components/common'
import type { DataTableColumn } from '../../../components/common/DataTable'
import type { BankFlowTransaction } from '../../../types'
import styles from './BankFlow.module.css'

const { Text } = Typography

function BankFlow() {
  const [uploadLoading, setUploadLoading] = useState(false)
  const [transactions, setTransactions] = useState<BankFlowTransaction[]>([])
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
      await bankFlowAPI.upload(file)
      message.success('上传成功，开始分析...')

      await bankFlowAPI.analyze(file)
      message.success('分析完成')

      const anomaliesResponse = await bankFlowAPI.getAnomalies()
      const anomalies = (anomaliesResponse as any)?.data || anomaliesResponse || []

      const statsResponse = await bankFlowAPI.getStats()
      const stats = (statsResponse as any)?.data || statsResponse || {}

      const transformedTransactions = Array.isArray(anomalies)
        ? anomalies.map((item: Record<string, unknown>, index: number) => ({
            id: String(index + 1),
            date: (item.transaction_date as string) || '',
            description: (item.transaction_summary as string) || (item.counterparty_name as string) || '未知交易',
            amount: (item.amount as number) || 0,
            category: ((item.amount as number) || 0) >= 0 ? '收入' : '支出',
            is_anomaly: true,
          }))
        : []

      setTransactions(transformedTransactions)
      setSummary({
        total_count: (stats.total_transactions as number) || 0,
        total_amount: (stats.total_amount as number) || 0,
        anomaly_count: anomalies.length,
        income: (stats.total_income as number) || 0,
        expense: (stats.total_expense as number) || 0,
      })
    } catch {
      message.error('上传或分析失败')
    } finally {
      setUploadLoading(false)
    }
    return false
  }

  const columns: DataTableColumn<BankFlowTransaction>[] = [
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
    <div className={styles.container}>
      <PageHeader
        title="银行流水分析"
        subtitle="上传银行流水文件，自动分析异常交易"
      />

      <Row gutter={16} className={styles.statsRow}>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="交易笔数"
            value={summary.total_count}
            prefix={<FileExcelOutlined />}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="总交易额"
            value={`¥ ${summary.total_amount.toLocaleString()}`}
            prefix={<DollarOutlined />}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="总收入"
            value={`¥ ${summary.income.toLocaleString()}`}
            prefix={<DollarOutlined />}
            valueStyle={{ color: '#52c41a' }}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="异常交易"
            value={summary.anomaly_count}
            prefix={<WarningOutlined />}
            valueStyle={{ color: '#f5222d' }}
          />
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
            className={styles.alert}
          />
        )}

        <DataTable
          columns={columns}
          data={transactions}
          loading={uploadLoading}
          rowKey="id"
          scroll={{ x: 1000, y: 'calc(100vh - 480px)' }}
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
