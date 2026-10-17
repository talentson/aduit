import { useState, useEffect } from 'react'
import {
  Card,
  Button,
  Tag,
  message,
  Typography,
  Row,
  Col,
  Upload,
  Alert,
  Tabs,
  Space,
  Tooltip,
} from 'antd'
import {
  UploadOutlined,
  FileExcelOutlined,
  WarningOutlined,
  DollarOutlined,
  ArrowDownOutlined,
  ArrowUpOutlined,
} from '@ant-design/icons'
import { bankFlowAPI } from '../../../api'
import { PageHeader, DataTable, MetricCard } from '../../../components/common'
import type { DataTableColumn } from '../../../components/common/DataTable'
import styles from './BankFlow.module.css'

const { Text } = Typography

interface BankFlowTx {
  id: string
  date: string
  description: string
  counterparty: string
  amount: number
  debit: number
  credit: number
  balance: number
  direction: string
  is_anomaly: boolean
  anomaly_type?: string
  anomaly_severity?: string
  anomaly_title?: string
}

const severityColorMap: Record<string, string> = {
  '重大': 'red',
  '重要': 'orange',
  '一般': 'gold',
}

function BankFlow() {
  const [uploadLoading, setUploadLoading] = useState(false)
  const [initialLoading, setInitialLoading] = useState(true)
  const [transactions, setTransactions] = useState<BankFlowTx[]>([])
  const [suspiciousTxs, setSuspiciousTxs] = useState<BankFlowTx[]>([])
  const [activeTab, setActiveTab] = useState('suspicious')
  const [_currentAnalysisId, setCurrentAnalysisId] = useState<string>('')
  const [summary, setSummary] = useState({
    total_count: 0,
    total_amount: 0,
    anomaly_count: 0,
    income: 0,
    expense: 0,
  })

  useEffect(() => {
    fetchInitialData()
  }, [])

  const fetchInitialData = async () => {
    setInitialLoading(true)
    try {
      const [statsResponse, _anomaliesResponse, suspiciousResponse] = await Promise.allSettled([
        bankFlowAPI.getStats(),
        bankFlowAPI.getAnomalies(),
        bankFlowAPI.getSuspicious(),
      ])

      if (statsResponse.status === 'fulfilled' && statsResponse.value) {
        const statsResult = statsResponse.value as any
        const stats = statsResult?.data || statsResult || {}
        setSummary({
          total_count: stats.total_transactions || 0,
          total_amount: (stats.total_inflow || 0) + (stats.total_outflow || 0),
          anomaly_count: stats.total || 0,
          income: stats.total_inflow || 0,
          expense: stats.total_outflow || 0,
        })
      }

      if (suspiciousResponse.status === 'fulfilled' && suspiciousResponse.value) {
        const suspResult = suspiciousResponse.value as any
        const items = suspResult?.items || suspResult?.data?.items || []
        if (Array.isArray(items)) {
          const mapped = mapTransactions(items, true)
          setSuspiciousTxs(mapped)
          if (mapped.length > 0) setActiveTab('suspicious')
        }
      }
    } catch {
      // silent
    } finally {
      setInitialLoading(false)
    }
  }

  const mapTransactions = (items: any[], markAnomaly: boolean): BankFlowTx[] => {
    return items.map((item, index) => {
      const amount = typeof item.amount === 'number' ? item.amount : (item.credit || 0) - (item.debit || 0)
      return {
        id: item.id || String(index + 1),
        date: item.date || item.trade_date || '',
        description: item.description || item.summary || '未知交易',
        counterparty: item.counterparty || item.counterparty_name || '',
        amount: amount,
        debit: item.debit || 0,
        credit: item.credit || 0,
        balance: item.balance || 0,
        direction: item.direction || (amount >= 0 ? '收入' : '支出'),
        is_anomaly: markAnomaly || !!item.is_anomaly || !!item.anomaly_type,
        anomaly_type: item.anomaly_type,
        anomaly_severity: item.anomaly_severity,
        anomaly_title: item.anomaly_title,
      }
    })
  }

  const handleUpload = async (file: File) => {
    setUploadLoading(true)
    try {
      const uploadResult = await bankFlowAPI.upload(file)
      const uploadData = (uploadResult as any)?.data || uploadResult || {}
      const importId = uploadData.import_id || ''
      message.success(`成功导入 ${uploadData.transactions_imported || 0} 笔交易，正在分析...`)

      if (importId) {
        setCurrentAnalysisId(importId)
      }

      const analyzeResult = await bankFlowAPI.analyze({ import_id: importId })
      const analyzeData = (analyzeResult as any)?.data || analyzeResult || {}
      const analysisId = analyzeData.analysis_id || importId || ''

      if (analyzeData.transactions && Array.isArray(analyzeData.transactions)) {
        setTransactions(mapTransactions(analyzeData.transactions, false))
      }

      const suspResp = await bankFlowAPI.getSuspicious(analysisId)
      const suspData = (suspResp as any)?.data || suspResp || {}
      const suspItems = suspData.items || []
      const mapped = mapTransactions(suspItems, true)
      setSuspiciousTxs(mapped)

      setSummary({
        total_count: analyzeData.total_transactions || uploadData.transactions_imported || 0,
        total_amount: (analyzeData.total_inflow || 0) + (analyzeData.total_outflow || 0),
        anomaly_count: analyzeData.anomalies_found || mapped.length,
        income: analyzeData.total_inflow || 0,
        expense: analyzeData.total_outflow || 0,
      })

      if (mapped.length > 0) {
        setActiveTab('suspicious')
        message.warning(`分析完成，发现 ${mapped.length} 笔异常交易`)
      } else {
        setActiveTab('all')
        message.success('分析完成，未发现明显异常交易')
      }
    } catch (err: any) {
      message.error(err?.message || '上传或分析失败')
    } finally {
      setUploadLoading(false)
    }
    return false
  }

  const txColumns: DataTableColumn<BankFlowTx>[] = [
    {
      title: '日期',
      dataIndex: 'date',
      key: 'date',
      width: 110,
    },
    {
      title: '摘要/用途',
      dataIndex: 'description',
      key: 'description',
      ellipsis: true,
    },
    {
      title: '对手方',
      dataIndex: 'counterparty',
      key: 'counterparty',
      width: 150,
      ellipsis: true,
      render: (cp: string) => cp || <Text type="secondary">-</Text>,
    },
    {
      title: '借方(支出)',
      dataIndex: 'debit',
      key: 'debit',
      width: 120,
      align: 'right',
      render: (v: number) => v > 0 ? (
        <Text style={{ color: '#f5222d' }}><ArrowUpOutlined /> {v.toLocaleString()}</Text>
      ) : <Text type="secondary">-</Text>,
    },
    {
      title: '贷方(收入)',
      dataIndex: 'credit',
      key: 'credit',
      width: 120,
      align: 'right',
      render: (v: number) => v > 0 ? (
        <Text style={{ color: '#52c41a' }}><ArrowDownOutlined /> {v.toLocaleString()}</Text>
      ) : <Text type="secondary">-</Text>,
    },
    {
      title: '余额',
      dataIndex: 'balance',
      key: 'balance',
      width: 120,
      align: 'right',
      render: (v: number) => v > 0 ? v.toLocaleString() : '-',
    },
    {
      title: '状态',
      dataIndex: 'is_anomaly',
      key: 'is_anomaly',
      width: 100,
      render: (_: boolean, record: BankFlowTx) =>
        record.is_anomaly ? (
          <Tooltip title={record.anomaly_title || record.anomaly_type}>
            <Tag color={severityColorMap[record.anomaly_severity || '一般'] || 'orange'} icon={<WarningOutlined />}>
              {record.anomaly_severity || '异常'}
            </Tag>
          </Tooltip>
        ) : (
          <Tag color="green">正常</Tag>
        ),
    },
  ]

  return (
    <div className={styles.container}>
      <PageHeader
        title="银行流水分析"
        subtitle="上传银行流水文件，自动识别异常交易、大额整数、资金回流等风险"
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
            prefix={<ArrowDownOutlined />}
            valueStyle={{ color: '#52c41a' }}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="异常交易"
            value={summary.anomaly_count}
            prefix={<WarningOutlined />}
            valueStyle={{ color: summary.anomaly_count > 0 ? '#f5222d' : undefined }}
          />
        </Col>
      </Row>

      <Card
        title="上传银行流水"
        extra={
          <Space>
            <Upload
              accept=".xlsx,.xls,.csv,.pdf,.png,.jpg,.jpeg,.bmp,.tiff,.tif,.webp"
              showUploadList={false}
              beforeUpload={handleUpload}
            >
              <Button type="primary" icon={<UploadOutlined />} loading={uploadLoading}>
                上传文件
              </Button>
            </Upload>
          </Space>
        }
      >
        <Alert
          message="支持的文件格式"
          description="Excel文件(.xlsx/.xls/.csv)、PDF电子银行对账单、扫描件图片(.png/.jpg/.jpeg/.bmp/.tiff/.webp)将自动OCR识别"
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
        />
        {suspiciousTxs.length > 0 && (
          <Alert
            message="发现异常交易"
            description={`检测到 ${suspiciousTxs.length} 笔异常交易，请重点关注。将鼠标悬停在异常标签上可查看异常类型。`}
            type="warning"
            showIcon
            icon={<WarningOutlined />}
            className={styles.alert}
            style={{ marginBottom: 16 }}
          />
        )}

        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          items={[
            {
              key: 'suspicious',
              label: `异常交易 (${suspiciousTxs.length})`,
              children: (
                <DataTable
                  columns={txColumns}
                  data={suspiciousTxs}
                  loading={uploadLoading || initialLoading}
                  rowKey="id"
                  scroll={{ x: 1000, y: 'calc(100vh - 520px)' }}
                  pagination={{ pageSize: 15 }}
                />
              ),
            },
            {
              key: 'all',
              label: `全部交易 (${transactions.length})`,
              children: (
                <DataTable
                  columns={txColumns}
                  data={transactions}
                  loading={uploadLoading || initialLoading}
                  rowKey="id"
                  scroll={{ x: 1000, y: 'calc(100vh - 520px)' }}
                  pagination={{ pageSize: 15 }}
                />
              ),
            },
          ]}
        />
      </Card>
    </div>
  )
}

export default BankFlow
