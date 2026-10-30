import { useState, useEffect, useCallback, useRef } from 'react'
import {
  Card, Button, Space, Table, Tabs, Tag, Upload, Select, Input, Form, Modal,
  message, Alert, Descriptions, Statistic, Row, Col, Empty, Tooltip,
  List, Typography, InputNumber, Dropdown, Popconfirm, Divider,
} from 'antd'
import {
  DatabaseOutlined, CodeOutlined, FileTextOutlined,
  BarChartOutlined, CloudUploadOutlined,
  PlayCircleOutlined, RobotOutlined, TableOutlined, FileExcelOutlined,
  FilePdfOutlined, FileImageOutlined, FileZipOutlined, WarningOutlined,
  CheckCircleOutlined, CloseCircleOutlined, ReloadOutlined, PlusOutlined,
  SearchOutlined, ExportOutlined, EyeOutlined,
  ApiOutlined, ClusterOutlined, DeleteOutlined, HistoryOutlined,
  ClearOutlined, CopyOutlined,
} from '@ant-design/icons'
import { dataCollectionAPI } from '../../../api'
import { PageHeader } from '../../../components/common'

const { Text } = Typography
const { TextArea } = Input
const { TabPane } = Tabs

interface TableInfo {
  name: string
  original_name: string
  row_count: number
  columns: { name: string; type: string }[]
  source_file: string
  data_category: string
}

interface QueryResult {
  success: boolean
  columns: string[]
  rows: Record<string, any>[]
  row_count: number
  execution_time_ms: number
  error?: string
  ai_insights: string[]
  anomalies: { type: string; column: string; row_index: number; value: any; description: string }[]
  affected_rows?: number
}

const DATA_CATEGORY_LABEL: Record<string, { label: string; color: string }> = {
  csv: { label: 'CSV', color: 'green' }, excel: { label: 'Excel', color: 'green' },
  json: { label: 'JSON', color: 'cyan' }, xml: { label: 'XML', color: 'cyan' },
  sqlite_db: { label: 'SQLite', color: 'purple' }, access: { label: 'Access', color: 'purple' },
  sql_dump: { label: 'SQL脚本', color: 'geekblue' },
  document: { label: '文档', color: 'blue' }, image: { label: '图片', color: 'orange' },
  log: { label: '日志', color: 'default' }, email: { label: '邮件', color: 'magenta' },
  archive: { label: '压缩包', color: 'gold' },
  unknown: { label: '未知', color: 'default' },
}

const FILE_ICON = (name: string) => {
  const ext = name.toLowerCase().split('.').pop()
  if (['xlsx', 'xls', 'csv', 'tsv', 'dbf', 'ods'].includes(ext || '')) return <FileExcelOutlined style={{ color: '#52c41a' }} />
  if (['pdf'].includes(ext || '')) return <FilePdfOutlined style={{ color: '#f5222d' }} />
  if (['png', 'jpg', 'jpeg', 'bmp', 'tiff', 'gif', 'webp'].includes(ext || '')) return <FileImageOutlined style={{ color: '#fa8c16' }} />
  if (['zip', 'rar', '7z'].includes(ext || '')) return <FileZipOutlined style={{ color: '#faad14' }} />
  if (['db', 'sqlite', 'sqlite3', 'mdb', 'accdb', 'sql', 'bak'].includes(ext || '')) return <DatabaseOutlined style={{ color: '#722ed1' }} />
  if (['docx', 'doc', 'pptx', 'ppt', 'txt', 'md', 'log'].includes(ext || '')) return <FileTextOutlined style={{ color: '#1890ff' }} />
  return <FileTextOutlined />
}

export default function DataCollection() {
  const [activeTab, setActiveTab] = useState('dashboard')
  const [stats, setStats] = useState<any>(null)
  const [tables, setTables] = useState<TableInfo[]>([])
  const [capabilities, setCapabilities] = useState<any>(null)
  const [loading, setLoading] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [fileList, setFileList] = useState<any[]>([])
  const [uploadResults, setUploadResults] = useState<any[]>([])
  const [selectedTable, setSelectedTable] = useState<string>('')
  const [tablePreview, setTablePreview] = useState<any>(null)
  const [_tableProfile, setTableProfile] = useState<any>(null)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [sqlText, setSqlText] = useState('-- 选择左侧数据表后点击"查询"按钮开始，或直接输入SQL语句\nSELECT * FROM ')
  const [queryResult, setQueryResult] = useState<QueryResult | null>(null)
  const [queryLoading, setQueryLoading] = useState(false)
  const [nlQuestion, setNlQuestion] = useState('')
  const [nlResult, setNlResult] = useState<any>(null)
  const [nlLoading, setNlLoading] = useState(false)
  const [dbModalVisible, setDbModalVisible] = useState(false)
  const [dbForm] = Form.useForm()
  const [dbConnecting, setDbConnecting] = useState(false)
  const [globalProfile, setGlobalProfile] = useState<any>(null)
  const [sqlHistory, setSqlHistory] = useState<any[]>([])
  const [suggestions, setSuggestions] = useState<any[]>([])
  const sqlTextRef = useRef<any>(null)

  const fetchStats = useCallback(async () => {
    try {
      const res: any = await dataCollectionAPI.getStatistics()
      setStats(res)
    } catch (e) { console.error(e) }
  }, [])

  const fetchTables = useCallback(async () => {
    try {
      const res: any = await dataCollectionAPI.listTables()
      setTables(res?.tables || [])
    } catch (e) { console.error(e) }
  }, [])

  const fetchCapabilities = useCallback(async () => {
    try {
      const res: any = await dataCollectionAPI.getCapabilities()
      setCapabilities(res)
    } catch (e) { console.error(e) }
  }, [])

  const fetchSqlHistory = useCallback(async () => {
    try {
      const res: any = await dataCollectionAPI.getSqlHistory(30)
      setSqlHistory(res?.history || [])
    } catch (e) { /* ignore */ }
  }, [])

  useEffect(() => {
    fetchStats()
    fetchTables()
    fetchCapabilities()
    fetchSqlHistory()
  }, [fetchStats, fetchTables, fetchCapabilities, fetchSqlHistory])

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (activeTab !== 'workbench') return
      if (e.key === 'F5' || (e.ctrlKey && e.key === 'Enter')) {
        e.preventDefault()
        executeQuery()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab, sqlText, queryLoading])

  const handleUpload = async () => {
    if (fileList.length === 0) { message.warning('请先选择文件'); return }
    setUploading(true)
    setUploadResults([])
    const files = fileList.map((f: any) => f.originFileObj || f)
    try {
      const res: any = await dataCollectionAPI.batchUpload(files)
      setUploadResults(res?.results || [])
      message.success(`批量导入完成：${res?.succeeded || 0}成功 / ${res?.failed || 0}失败，共${res?.total_tables || 0}张表，${res?.total_rows || 0}条记录`)
      setFileList([])
      fetchTables()
      fetchStats()
      if (res?.industry_detection) {
        // 后端那个 `confidence` 是 `min(命中关键词数 / 5, 1.0)`，是一个刻度不是概率；
        // 直接乘 100 显示成"置信度 %"就是让审计员把一个数词的东西当成把握。改读真实依据：命中几个词。
        const hits = res.industry_detection.scores?.[res.industry_detection.industry_name] ?? 0
        message.info(`自动检测行业类型：${res.industry_detection.industry_name}（命中关键词 ${hits} 个，规则判定，不是概率）`)
      }
    } catch (e: any) {
      message.error(`上传失败：${e?.message || '未知错误'}`)
    } finally {
      setUploading(false)
    }
  }

  const viewTablePreview = async (tableName: string) => {
    setSelectedTable(tableName)
    setPreviewLoading(true)
    setTableProfile(null)
    try {
      const [prevRes, sugRes]: any[] = await Promise.all([
        dataCollectionAPI.getTablePreview(tableName, 100),
        dataCollectionAPI.getQuerySuggestions(tableName).catch(() => ({ suggestions: [] })),
      ])
      setTablePreview(prevRes)
      setSuggestions(sugRes?.suggestions || [])
    } catch (e: any) {
      message.error(`加载表数据失败：${e?.message || '未知错误'}`)
    } finally {
      setPreviewLoading(false)
    }
  }

  const executeQuery = async () => {
    if (!sqlText.trim() || sqlText.startsWith('--') && !sqlText.includes('SELECT') && !sqlText.includes('select')) {
      message.warning('请输入SQL语句')
      return
    }
    setQueryLoading(true)
    setQueryResult(null)
    try {
      const res: any = await dataCollectionAPI.executeSQL(sqlText, 1000)
      setQueryResult(res)
      fetchSqlHistory()
      if (res.affected_rows > 0) {
        message.success(`执行成功，影响 ${res.affected_rows} 行`)
        fetchTables()
      }
    } catch (e: any) {
      setQueryResult({ success: false, error: e?.message || '查询失败', columns: [], rows: [], row_count: 0, execution_time_ms: 0, ai_insights: [], anomalies: [] })
      message.error(`查询失败：${e?.message || '未知错误'}`)
    } finally {
      setQueryLoading(false)
    }
  }

  const handleNlAsk = async () => {
    if (!nlQuestion.trim()) { message.warning('请输入查询问题'); return }
    setNlLoading(true)
    setNlResult(null)
    try {
      const res: any = await dataCollectionAPI.aiAsk(nlQuestion, 500)
      setNlResult(res)
      if (res?.sql) {
        setSqlText(res.sql)
      }
    } catch (e: any) {
      message.error(`AI查询失败：${e?.message || '未知错误'}`)
    } finally {
      setNlLoading(false)
    }
  }

  const handleDeleteTable = async (tableName: string) => {
    try {
      await dataCollectionAPI.deleteTable(tableName)
      message.success(`已删除表 ${tableName}`)
      if (selectedTable === tableName) {
        setSelectedTable('')
        setTablePreview(null)
      }
      fetchTables()
      fetchStats()
    } catch (e: any) {
      message.error(`删除失败：${e?.message || '未知错误'}`)
    }
  }

  const handleCleanup = async () => {
    try {
      const res: any = await dataCollectionAPI.cleanupTables()
      message.success(`已清理 ${res?.count || 0} 张空表`)
      fetchTables()
    } catch (e: any) {
      message.error(`清理失败：${e?.message || '未知错误'}`)
    }
  }

  const handleExport = async (tableName: string, format: string) => {
    try {
      const res: any = await dataCollectionAPI.exportTable(tableName, format as any)
      const blob = res instanceof Blob ? res : new Blob([res])
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${tableName}.${format}`
      a.click()
      URL.revokeObjectURL(url)
      message.success(`已导出 ${tableName}.${format}`)
    } catch (e: any) {
      message.error(`导出失败：${e?.message || '未知错误'}`)
    }
  }

  const handleDbConnect = async () => {
    let values
    try {
      values = await dbForm.validateFields()
    } catch {
      return
    }
    setDbConnecting(true)
    try {
      const res: any = await dataCollectionAPI.connectDatabase(values)
      message.success(`数据库连接成功，已导入 ${res?.tables_imported?.length || 0} 张表`)
      setDbModalVisible(false)
      dbForm.resetFields()
      fetchTables()
      fetchStats()
    } catch (e: any) {
      message.error(`连接失败：${e?.message || '未知错误'}`)
    } finally {
      setDbConnecting(false)
    }
  }

  const handleQuickQuery = (q: string, tableName?: string) => {
    let sql = q
    if (tableName) sql = q.replace(/\{table\}/g, `"${tableName}"`)
    setSqlText(sql)
    setActiveTab('workbench')
    setTimeout(() => executeQuery(), 100)
  }

  const renderDashboard = () => {
    const s = stats
    const byType = s?.tables_by_type || {}
    return (
      <Space direction="vertical" size="large" style={{ width: '100%' }}>
        <Row gutter={16}>
          <Col span={6}><Card><Statistic title="已导入数据表" value={s?.total_tables || 0} prefix={<TableOutlined />} /></Card></Col>
          <Col span={6}><Card><Statistic title="总记录数" value={s?.total_rows || 0} prefix={<ClusterOutlined />} formatter={(v: any) => (v || 0).toLocaleString()} /></Card></Col>
          <Col span={6}><Card><Statistic title="结构化数据表" value={s?.structured_tables || 0} prefix={<DatabaseOutlined />} valueStyle={{ color: '#1890ff' }} /></Card></Col>
          <Col span={6}><Card><Statistic title="非结构化文件" value={s?.unstructured_tables || 0} prefix={<FileTextOutlined />} valueStyle={{ color: '#52c41a' }} /></Card></Col>
        </Row>
        {s?.industry && (
          <Card title="行业自动检测" size="small">
            <Descriptions column={2} size="small">
              <Descriptions.Item label="检测结果">
                <Tag color="blue" style={{ fontSize: 14 }}>{s.industry.industry_name}</Tag>
                <Text type="secondary"> 命中关键词 {s.industry.scores?.[s.industry.industry_name] ?? 0} 个（规则判定，不是概率）</Text>
              </Descriptions.Item>
              <Descriptions.Item label="风险关键词">
                {s.industry.risk_keywords?.slice(0, 6).map((k: string) => (
                  <Tag key={k} color="red">{k}</Tag>
                ))}
              </Descriptions.Item>
            </Descriptions>
          </Card>
        )}
        <Card title="数据分类统计" size="small">
          <Row gutter={[16, 16]}>
            {Object.entries(byType).map(([key, val]: [string, any]) => {
              const labels: Record<string, string> = {
                financial: '财务数据', business: '业务数据', document: '文档',
                image: '图片', log: '日志', email: '邮件',
              }
              return (
                <Col span={4} key={key}>
                  <Card size="small" style={{ textAlign: 'center' }}>
                    <div style={{ fontSize: 28, fontWeight: 600, color: '#1890ff' }}>{val || 0}</div>
                    <div style={{ color: '#888' }}>{labels[key] || key}</div>
                  </Card>
                </Col>
              )
            })}
          </Row>
        </Card>
        <Card
          title="已导入数据表"
          size="small"
          extra={<Space>
            <Button size="small" danger icon={<DeleteOutlined />} onClick={handleCleanup}>清理空表</Button>
            <Button icon={<ReloadOutlined />} size="small" onClick={() => { fetchTables(); fetchStats() }}>刷新</Button>
            <Button icon={<CloudUploadOutlined />} size="small" type="primary" onClick={() => setActiveTab('upload')}>导入数据</Button>
          </Space>}
        >
          <Table
            size="small"
            dataSource={tables}
            rowKey="name"
            pagination={{ pageSize: 10 }}
            columns={[
              { title: '表名', dataIndex: 'name', key: 'name', width: 200, render: (n: string, r: TableInfo) => (
                <Space direction="vertical" size={0}>
                  <Text code copyable>{n}</Text>
                  {r.original_name && r.original_name !== n.replace(/^t_/, '') && (
                    <Text type="secondary" style={{ fontSize: 11 }}>原名: {r.original_name}</Text>
                  )}
                </Space>
              )},
              { title: '来源', dataIndex: 'source_file', key: 'src', width: 140, ellipsis: true, render: (v: string) => v || '-' },
              { title: '记录数', dataIndex: 'row_count', key: 'row_count', width: 100, render: (v: number) => v?.toLocaleString?.() ?? 0, sorter: (a: any, b: any) => a.row_count - b.row_count },
              { title: '列数', key: 'cols', width: 70, render: (_: any, r: TableInfo) => r.columns?.length || 0 },
              { title: '类型', key: 'cat', width: 80, render: (_: any, r: TableInfo) => {
                const cat = DATA_CATEGORY_LABEL[r.data_category] ?? DATA_CATEGORY_LABEL.unknown
                return <Tag color={cat!.color}>{cat!.label}</Tag>
              }},
              { title: '字段', key: 'fields', ellipsis: true, render: (_: any, r: TableInfo) => (
                <Space size={[4, 4]} wrap>
                  {r.columns?.slice(0, 5).map((c: any) => (
                    <Tag key={c.name} color={c.type === 'INTEGER' || c.type === 'REAL' ? 'blue' : c.type === 'DATE' || c.type === 'DATETIME' ? 'green' : 'default'}>{c.name}</Tag>
                  ))}
                  {r.columns && r.columns.length > 5 && <Tag>...+{r.columns.length - 5}</Tag>}
                </Space>
              )},
              { title: '操作', key: 'op', width: 240, render: (_: any, r: TableInfo) => (
                <Space>
                  <Button size="small" icon={<EyeOutlined />} onClick={() => { setActiveTab('browser'); viewTablePreview(r.name) }}>查看</Button>
                  <Button size="small" icon={<CodeOutlined />} onClick={() => handleQuickQuery('SELECT * FROM "{table}" LIMIT 100', r.name)}>查询</Button>
                  <Dropdown menu={{ items: [
                    { key: 'csv', label: '导出CSV' }, { key: 'json', label: '导出JSON' },
                    { key: 'xlsx', label: '导出Excel' }, { key: 'sql', label: '导出SQL' },
                  ], onClick: ({ key }) => handleExport(r.name, key) }}>
                    <Button size="small" icon={<ExportOutlined />}>导出</Button>
                  </Dropdown>
                  <Popconfirm title={`确定删除表 ${r.name}?`} onConfirm={() => handleDeleteTable(r.name)} okText="删除" cancelText="取消">
                    <Button size="small" danger icon={<DeleteOutlined />} />
                  </Popconfirm>
                </Space>
              )},
            ]}
          />
        </Card>
      </Space>
    )
  }

  const renderUpload = () => (
    <Space direction="vertical" size="middle" style={{ width: '100%' }}>
      {capabilities && (
        <Row gutter={16}>
          <Col span={12}>
            <Card title="结构化数据" size="small" type="inner">
              <List size="small" dataSource={capabilities.structured_formats || []} renderItem={(f: any) => (
                <List.Item>
                  <Space><Tag color="blue">{f.ext}</Tag><Text strong>{f.label}</Text></Space>
                  <Text type="secondary" style={{ fontSize: 12 }}>{f.desc}</Text>
                </List.Item>
              )} />
            </Card>
          </Col>
          <Col span={12}>
            <Card title="非结构化数据" size="small" type="inner">
              <List size="small" dataSource={capabilities.unstructured_formats || []} renderItem={(f: any) => (
                <List.Item>
                  <Space><Tag color="green">{f.ext}</Tag><Text strong>{f.label}</Text></Space>
                  <Text type="secondary" style={{ fontSize: 12 }}>{f.desc}</Text>
                </List.Item>
              )} />
            </Card>
          </Col>
        </Row>
      )}
      <Card title="批量上传数据文件">
        <Upload.Dragger
          multiple fileList={fileList} onChange={({ fileList: fl }) => setFileList(fl)}
          beforeUpload={() => false}
          accept=".xlsx,.xls,.csv,.tsv,.json,.xml,.db,.sqlite,.sqlite3,.mdb,.accdb,.sql,.bak,.pdf,.docx,.doc,.pptx,.ppt,.txt,.md,.log,.eml,.png,.jpg,.jpeg,.bmp,.tiff,.webp,.svg,.zip,.rar,.7z,.dbf,.parquet,.html,.htm,.rtf,.ods,.odt,.odp,.epub"
        >
          <p className="ant-upload-drag-icon"><CloudUploadOutlined style={{ fontSize: 48, color: '#1890ff' }} /></p>
          <p className="ant-upload-text">点击或拖拽文件到此区域上传</p>
          <p className="ant-upload-hint">支持 Excel/CSV/JSON/XML/数据库文件(SQLite/Access/SQL Dump)/PDF/Word/PPT/HTML/RTF/OpenDocument(ODS/ODT/ODP)/EPUB/图片/日志/ZIP/RAR/7z等</p>
        </Upload.Dragger>
        <div style={{ marginTop: 16, textAlign: 'center' }}>
          <Space>
            <Button size="large" onClick={() => setFileList([])} disabled={fileList.length === 0 || uploading}>清空</Button>
            <Button type="primary" size="large" icon={<PlayCircleOutlined />} loading={uploading} onClick={handleUpload} disabled={fileList.length === 0}>
              {uploading ? '导入中...' : `开始导入 (${fileList.length} 个文件)`}
            </Button>
            <Button size="large" icon={<ApiOutlined />} onClick={() => setDbModalVisible(true)}>连接数据库</Button>
          </Space>
        </div>
      </Card>
      {uploadResults.length > 0 && (
        <Card title="导入结果" size="small">
          <Table size="small" dataSource={uploadResults} rowKey="filename" pagination={false}
            columns={[
              { title: '文件名', dataIndex: 'filename', key: 'filename', render: (n: string) => <Space>{FILE_ICON(n)}<Text>{n}</Text></Space> },
              { title: '状态', dataIndex: 'status', key: 'status', width: 100, render: (s: string) =>
                s === 'completed' ? <Tag icon={<CheckCircleOutlined />} color="success">成功</Tag> :
                s === 'failed' ? <Tag icon={<CloseCircleOutlined />} color="error">失败</Tag> :
                <Tag icon={<WarningOutlined />} color="warning">跳过</Tag>
              },
              { title: '表数', dataIndex: 'table_count', key: 'tc', width: 80 },
              { title: '记录数', dataIndex: 'total_rows', key: 'tr', width: 100, render: (v: number) => v?.toLocaleString?.() || 0 },
              { title: '错误信息', dataIndex: 'error', key: 'err', ellipsis: true, render: (e: string) => e ? <Text type="danger">{e}</Text> : '-' },
            ]}
          />
        </Card>
      )}
    </Space>
  )

  const renderBrowser = () => (
    <Row gutter={16}>
      <Col span={7}>
        <Card
          title={<Space><TableOutlined /> 数据表列表</Space>}
          size="small"
          extra={<Button size="small" type="text" icon={<ReloadOutlined />} onClick={fetchTables} />}
          style={{ height: 'calc(100vh - 280px)', overflow: 'auto' }}
          styles={{ body: { padding: 8 } }}
        >
          {tables.length === 0 ? (
            <Empty description="暂无数据，请先导入文件或连接数据库" />
          ) : (
            <div>
              {tables.map((t: TableInfo) => (
                <div
                  key={t.name}
                  onClick={() => viewTablePreview(t.name)}
                  style={{
                    padding: '8px 12px', cursor: 'pointer', borderRadius: 4, marginBottom: 2,
                    background: selectedTable === t.name ? '#e6f7ff' : 'transparent',
                    border: selectedTable === t.name ? '1px solid #1890ff' : '1px solid transparent',
                  }}
                >
                  <Text strong style={{ fontSize: 13 }}>{t.original_name || t.name}</Text>
                  <div style={{ fontSize: 11, color: '#888' }}>
                    {(t.row_count || 0).toLocaleString()} 行 · {t.columns?.length || 0} 列
                    {t.source_file && <span> · {t.source_file}</span>}
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </Col>
      <Col span={17}>
        {!selectedTable ? (
          <Card><Empty description="请在左侧选择数据表" /></Card>
        ) : previewLoading ? (
          <Card loading={true} />
        ) : tablePreview ? (
          <Space direction="vertical" size="middle" style={{ width: '100%' }}>
            <Card size="small">
              <Descriptions size="small" column={3}>
                <Descriptions.Item label="表名"><Text code copyable>{tablePreview.table_name}</Text></Descriptions.Item>
                <Descriptions.Item label="原名">{tablePreview.original_name || '-'}</Descriptions.Item>
                <Descriptions.Item label="总记录数">{(tablePreview.total_rows || 0).toLocaleString()}</Descriptions.Item>
              </Descriptions>
              <Divider style={{ margin: '8px 0' }} />
              <Space wrap>
                <Button size="small" icon={<CodeOutlined />} onClick={() => handleQuickQuery(`SELECT * FROM "${tablePreview.table_name}" LIMIT 500`)}>SQL查询</Button>
                <Button size="small" icon={<BarChartOutlined />} onClick={() => { setActiveTab('profile'); setTimeout(() => dataCollectionAPI.getTableProfile(tablePreview.table_name).then(setTableProfile), 100) }}>数据画像</Button>
                <Dropdown menu={{ items: [
                  { key: 'csv', label: 'CSV' }, { key: 'json', label: 'JSON' },
                  { key: 'xlsx', label: 'Excel' }, { key: 'sql', label: 'SQL' },
                ], onClick: ({ key }) => handleExport(tablePreview.table_name, key) }}>
                  <Button size="small" icon={<ExportOutlined />}>导出</Button>
                </Dropdown>
                <Popconfirm title={`确定删除表 ${tablePreview.table_name}?`} onConfirm={() => handleDeleteTable(tablePreview.table_name)} okText="删除" cancelText="取消">
                  <Button size="small" danger icon={<DeleteOutlined />}>删除表</Button>
                </Popconfirm>
              </Space>
            </Card>
            {suggestions.length > 0 && (
              <Card title="智能查询建议" size="small">
                <Space wrap>
                  {suggestions.map((s: any, i: number) => (
                    <Tag.CheckableTag key={i} checked={false} onChange={() => { setSqlText(s.sql); setActiveTab('workbench') }} style={{ cursor: 'pointer', fontSize: 12, padding: '4px 8px' }}>
                      {s.label}
                    </Tag.CheckableTag>
                  ))}
                </Space>
              </Card>
            )}
            <Card title="数据预览（前100行）" size="small">
              <Table
                size="small" scroll={{ x: 'max-content', y: 400 }}
                dataSource={tablePreview.rows?.map((r: any, i: number) => ({ ...r, _key: i })) || []}
                rowKey="_key" pagination={false}
                columns={(tablePreview.columns || []).filter((c: string) => c !== '_row_id').map((col: string) => ({
                  title: col, dataIndex: col, key: col, width: 150, ellipsis: true,
                  render: (v: any) => v === null || v === undefined ? <Text type="secondary" style={{ fontSize: 11 }}>NULL</Text> : String(v),
                }))}
              />
            </Card>
          </Space>
        ) : null}
      </Col>
    </Row>
  )

  const renderWorkbench = () => (
    <Space direction="vertical" size="middle" style={{ width: '100%' }}>
      <Card title={<Space><RobotOutlined /> AI智能查询（自然语言→SQL）</Space>} size="small">
        <Space.Compact style={{ width: '100%' }}>
          <Input
            placeholder="用中文提问，例如：查询金额最大的10条记录、按部门统计借方金额合计、查找异常大额记录..."
            value={nlQuestion} onChange={e => setNlQuestion(e.target.value)}
            onPressEnter={handleNlAsk} size="large" prefix={<SearchOutlined />}
          />
          <Button type="primary" size="large" icon={<RobotOutlined />} loading={nlLoading} onClick={handleNlAsk}>AI查询</Button>
        </Space.Compact>
        <div style={{ marginTop: 8, fontSize: 12, color: '#888' }}>
          支持关键词：全部/所有、统计/总数、求和/合计、平均、最大/最小、分组/分类、前N条/排名。结果自动包含AI洞察和异常检测。
        </div>
        {nlResult && (
          <div style={{ marginTop: 12 }}>
            <Alert type="info" showIcon message={nlResult.explanation || 'AI分析结果'} description={
              <div>
                <div style={{ marginBottom: 8 }}>
                  <Text type="secondary">生成SQL：</Text>
                  <Space>
                    <Text code copyable style={{ fontSize: 12 }}>{nlResult.sql || '(无)'}</Text>
                    {nlResult.sql && <Button size="small" icon={<CopyOutlined />} onClick={() => { setSqlText(nlResult.sql) }}>填入编辑器</Button>}
                  </Space>
                </div>
                {nlResult.result?.ai_insights?.length > 0 && (
                  <div style={{ marginBottom: 8 }}>
                    <Text strong>AI洞察：</Text>
                    <ul style={{ margin: '4px 0 0 20px', padding: 0 }}>
                      {nlResult.result.ai_insights.map((ins: string, i: number) => (
                        <li key={i} style={{ color: ins.startsWith('⚠') ? '#f5222d' : '#52c41a' }}>{ins}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            } />
          </div>
        )}
      </Card>
      <Card title={<Space><CodeOutlined /> SQL工作台</Space>} size="small" extra={
        <Space>
          {tables.length > 0 && (
            <Select placeholder="选择表" size="small" style={{ width: 200 }} allowClear showSearch
              onChange={v => setSqlText(`SELECT * FROM "${v}" LIMIT 100`)}
              options={tables.map((t: TableInfo) => ({ value: t.name, label: `${t.original_name || t.name} (${(t.row_count||0).toLocaleString()}行)` }))}
            />
          )}
          <Button size="small" icon={<HistoryOutlined />} onClick={fetchSqlHistory}>历史</Button>
        </Space>
      }>
        <TextArea
          ref={sqlTextRef} value={sqlText} onChange={e => setSqlText(e.target.value)}
          placeholder="输入SQL查询语句（SQLite语法）。支持SELECT/WHERE/GROUP BY/ORDER BY/JOIN，也支持INSERT/UPDATE/DELETE/CREATE TABLE等。"
          rows={8} style={{ fontFamily: 'Consolas, Monaco, monospace', fontSize: 13 }}
        />
        <div style={{ marginTop: 8, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <Space>
            <Text type="secondary" style={{ fontSize: 12 }}>快捷键：F5 或 Ctrl+Enter 执行</Text>
            {queryResult?.affected_rows !== undefined && queryResult.affected_rows > 0 && (
              <Tag color="blue">影响 {queryResult.affected_rows} 行</Tag>
            )}
          </Space>
          <Space>
            <Button icon={<ClearOutlined />} onClick={() => setSqlText('')}>清空</Button>
            <Button type="primary" icon={<PlayCircleOutlined />} loading={queryLoading} onClick={executeQuery}>执行查询</Button>
          </Space>
        </div>
      </Card>
      {sqlHistory.length > 0 && (
        <Card title={<Space><HistoryOutlined /> SQL执行历史</Space>} size="small">
          <List size="small" dataSource={sqlHistory.slice(0, 10)} renderItem={(h: any) => (
            <List.Item actions={[
              <Button key="run" size="small" type="link" onClick={() => { setSqlText(h.sql_text); setTimeout(executeQuery, 100) }}>执行</Button>,
              <Button key="copy" size="small" type="link" onClick={() => { setSqlText(h.sql_text); message.success('已填入编辑器') }}>填入</Button>,
            ]}>
              <List.Item.Meta
                avatar={h.success ? <CheckCircleOutlined style={{ color: '#52c41a' }} /> : <CloseCircleOutlined style={{ color: '#ff4d4f' }} />}
                title={<Text code ellipsis style={{ maxWidth: 500, fontSize: 12 }}>{h.sql_text}</Text>}
                description={<Text type="secondary" style={{ fontSize: 11 }}>{h.execution_time_ms}ms · {h.executed_at}</Text>}
              />
            </List.Item>
          )} />
        </Card>
      )}
      {queryResult && (
        <Card size="small" title={
          <Space>
            {queryResult.success
              ? <Tag color="success" icon={<CheckCircleOutlined />}>执行成功</Tag>
              : <Tag color="error" icon={<CloseCircleOutlined />}>执行失败</Tag>}
            <Text type="secondary">
              {queryResult.success
                ? `${queryResult.row_count} 行 · ${queryResult.execution_time_ms}ms · ${queryResult.columns?.length || 0} 列${queryResult.affected_rows ? ` · 影响${queryResult.affected_rows}行` : ''}`
                : queryResult.error}
            </Text>
          </Space>
        }>
          {queryResult.success && queryResult.rows?.length > 0 ? (
            <Space direction="vertical" size="middle" style={{ width: '100%' }}>
              {(queryResult.ai_insights?.length > 0 || queryResult.anomalies?.length > 0) && (
                <Alert type="warning" showIcon message="智能分析结果" description={
                  <div>
                    {queryResult.ai_insights?.length > 0 && queryResult.ai_insights.map((ins: string, i: number) => (
                      <div key={i} style={{ color: ins.startsWith('⚠') ? '#f5222d' : '#389e0d' }}>• {ins}</div>
                    ))}
                    {queryResult.anomalies?.length > 0 && (
                      <div>
                        <Text strong type="warning">检测到 {queryResult.anomalies.length} 处异常：</Text>
                        <ul style={{ margin: '4px 0 0 20px', padding: 0 }}>
                          {queryResult.anomalies.slice(0, 10).map((a: any, i: number) => (
                            <li key={i} style={{ color: '#d46b08', fontSize: 12 }}>{a.description}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                } />
              )}
              <Table size="small" scroll={{ x: 'max-content', y: 400 }}
                dataSource={queryResult.rows.map((r: any, i: number) => ({ ...r, _key: i }))}
                rowKey="_key" pagination={{ pageSize: 50, showSizeChanger: true }}
                columns={(queryResult.columns || []).map((col: string) => ({
                  title: col, dataIndex: col, key: col, width: 150, ellipsis: true, sorter: (a: any, b: any) => {
                    const va = a[col], vb = b[col]
                    if (typeof va === 'number' && typeof vb === 'number') return va - vb
                    return String(va ?? '').localeCompare(String(vb ?? ''))
                  },
                  render: (v: any) => v === null || v === undefined ? <Text type="secondary" style={{ fontSize: 11 }}>NULL</Text> : String(v),
                }))}
              />
            </Space>
          ) : queryResult.success ? (
            (queryResult.affected_rows ?? 0) > 0
              ? <Alert type="success" message={`SQL执行成功，影响 ${queryResult.affected_rows} 行`} />
              : <Empty description="查询执行成功，但无返回结果" />
          ) : (
            <Alert type="error" message={queryResult.error} />
          )}
        </Card>
      )}
    </Space>
  )

  const renderProfile = () => (
    <Space direction="vertical" size="middle" style={{ width: '100%' }}>
      <div style={{ textAlign: 'right' }}>
        <Button icon={<BarChartOutlined />} type="primary" onClick={async () => {
          setLoading(true)
          try {
            const res: any = await dataCollectionAPI.getGlobalProfile()
            setGlobalProfile(res)
          } finally { setLoading(false) }
        }} loading={loading}>生成全局数据画像</Button>
      </div>
      {globalProfile?.profile && (
        <>
          <Row gutter={16}>
            <Col span={6}><Card><Statistic title="数据表总数" value={globalProfile.profile.summary.total_tables} prefix={<DatabaseOutlined />} /></Card></Col>
            <Col span={6}><Card><Statistic title="记录总数" value={globalProfile.profile.summary.total_rows} prefix={<ClusterOutlined />} formatter={(v: any) => v?.toLocaleString?.()} /></Card></Col>
            <Col span={6}><Card><Statistic title="警告问题" value={globalProfile.profile.summary.issues_by_severity?.warning || 0} valueStyle={{ color: '#fa8c16' }} prefix={<WarningOutlined />} /></Card></Col>
            <Col span={6}><Card><Statistic title="提示信息" value={globalProfile.profile.summary.issues_by_severity?.info || 0} valueStyle={{ color: '#1890ff' }} prefix={<FileTextOutlined />} /></Card></Col>
          </Row>
          {globalProfile.profile.join_recommendations?.length > 0 && (
            <Card title={<Space><ClusterOutlined /> 智能表关联推荐（JOIN建议）</Space>} size="small">
              <List size="small" dataSource={globalProfile.profile.join_recommendations.slice(0, 6)} renderItem={(rec: any) => (
                <List.Item actions={[
                  <Button key="run" size="small" type="link" onClick={() => { setSqlText(rec.suggested_sql); setActiveTab('workbench') }}>在SQL工作台打开</Button>,
                ]}>
                  <List.Item.Meta
                    // 后端 `confidence = min(共同键数 × 0.3, 0.9)` 只用来排序，不是概率；
                    // 这里显示能核对的那个数：共同键有几个。
                    avatar={<Tag color="purple" style={{ fontSize: 12 }}>共同键 {rec.join_keys?.length || 0}</Tag>}
                    title={
                      <Space>
                        <Text code>{rec.original1 || rec.table1}</Text>
                        <Text type="secondary">JOIN</Text>
                        <Text code>{rec.original2 || rec.table2}</Text>
                      </Space>
                    }
                    description={
                      <Space direction="vertical" size={0}>
                        <Text type="secondary" style={{ fontSize: 12 }}>关联字段: {rec.join_keys?.map((k: string) => <Tag key={k} color="blue">{k}</Tag>)}</Text>
                        <Text code style={{ fontSize: 11 }}>{rec.suggested_sql?.slice(0, 120)}...</Text>
                      </Space>
                    }
                  />
                </List.Item>
              )} />
            </Card>
          )}
          <Card title="各表数据质量报告" size="small">
            <Table size="small" dataSource={Object.entries(globalProfile.profile.tables || {}).map(([name, info]: [string, any]) => ({ name, ...info, _key: name }))}
              rowKey="_key" pagination={{ pageSize: 20 }}
              columns={[
                { title: '表名', dataIndex: 'name', key: 'name', render: (n: string) => <Text code copyable>{n}</Text> },
                { title: '记录数', dataIndex: 'total_rows', key: 'tr', width: 100, render: (v: number) => v?.toLocaleString?.() },
                { title: '字段数', dataIndex: 'column_count', key: 'cc', width: 80 },
                { title: '质量问题', dataIndex: 'issues', key: 'iss', width: 130,
                  render: (iss: any[]) => {
                    const warnings = iss?.filter((i: any) => i.severity === 'warning').length || 0
                    const infos = iss?.filter((i: any) => i.severity === 'info').length || 0
                    return iss?.length > 0
                      ? <Space size={4}>
                        {warnings > 0 && <Tag color="orange">{warnings} 警告</Tag>}
                        {infos > 0 && <Tag color="blue">{infos} 提示</Tag>}
                      </Space>
                      : <Tag color="green">无问题</Tag>
                  }
                },
                { title: '问题详情', key: 'detail', render: (_: any, r: any) => (
                  <Space wrap>
                    {r.issues?.slice(0, 4).map((iss: any, i: number) => (
                      <Tooltip key={i} title={iss.description}>
                        <Tag color={iss.severity === 'warning' ? 'orange' : 'blue'}>{iss.column}</Tag>
                      </Tooltip>
                    ))}
                    {r.issues?.length > 4 && <Tag>+{r.issues.length - 4}</Tag>}
                  </Space>
                )},
              ]}
              expandable={{
                expandedRowRender: (r: any) => (
                  <div>
                    {r.issues?.length > 0 && (
                      <Alert style={{ marginBottom: 8 }} type="warning" showIcon message={
                        <List size="small" dataSource={r.issues} renderItem={(iss: any) => (
                          <List.Item>
                            <Space>
                              <Tag color={iss.severity === 'warning' ? 'orange' : 'blue'}>{iss.type}</Tag>
                              <Text strong>{iss.column}:</Text>
                              <Text>{iss.description}</Text>
                            </Space>
                          </List.Item>
                        )} />
                      } />
                    )}
                    <Table size="small" pagination={false}
                      dataSource={Object.entries(r.columns || {}).map(([name, st]: [string, any]) => ({ name, ...st, _key: name }))}
                      rowKey="_key"
                      columns={[
                        { title: '字段名', dataIndex: 'name', key: 'n' },
                        { title: '空值率', dataIndex: 'null_rate', key: 'nr', width: 90, render: (v: number, _c: any) => {
                          const pct = Math.round((v||0)*100)
                          return <Text type={pct > 50 ? 'danger' : pct > 20 ? 'warning' : undefined}>{pct}%</Text>
                        }},
                        { title: '唯一值', dataIndex: 'unique_count', key: 'uc', width: 90 },
                        { title: '基数率', dataIndex: 'unique_rate', key: 'ur', width: 90, render: (v: number) => v !== undefined ? `${Math.round((v||0)*100)}%` : '-' },
                        { title: '合计', dataIndex: 'sum', key: 'sum', width: 130, render: (v: number) => v !== undefined ? Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 }) : '-' },
                        { title: '平均', dataIndex: 'avg', key: 'avg', width: 110, render: (v: number) => v !== undefined ? Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 }) : '-' },
                        { title: '最小', dataIndex: 'min', key: 'min', width: 100, render: (v: number) => v !== undefined ? Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 }) : '-' },
                        { title: '最大', dataIndex: 'max', key: 'max', width: 100, render: (v: number) => v !== undefined ? Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 }) : '-' },
                      ]}
                    />
                  </div>
                ),
              }}
            />
          </Card>
        </>
      )}
    </Space>
  )

  return (
    <div style={{ padding: '16px 24px' }}>
      <PageHeader title="数据采集工作台" subtitle="多源数据接入 · SQL AI辅助分析 · 行业模板适配 · 数据质量画像" extra={
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => { fetchStats(); fetchTables() }}>刷新</Button>
          <Button type="primary" icon={<CloudUploadOutlined />} onClick={() => setActiveTab('upload')}>导入数据</Button>
          <Button icon={<ApiOutlined />} onClick={() => setDbModalVisible(true)}>连接数据库</Button>
        </Space>
      } />
      <Tabs activeKey={activeTab} onChange={setActiveTab} size="large" style={{ marginTop: 16 }}>
        <TabPane tab={<span><BarChartOutlined />仪表盘</span>} key="dashboard" />
        <TabPane tab={<span><CloudUploadOutlined />文件上传</span>} key="upload" />
        <TabPane tab={<span><ApiOutlined />数据库连接</span>} key="database" />
        <TabPane tab={<span><TableOutlined />数据浏览</span>} key="browser" />
        <TabPane tab={<span><CodeOutlined />SQL工作台</span>} key="workbench" />
        <TabPane tab={<span><BarChartOutlined />数据画像</span>} key="profile" />
      </Tabs>
      <div style={{ marginTop: 16 }}>
        {activeTab === 'dashboard' && renderDashboard()}
        {activeTab === 'upload' && renderUpload()}
        {activeTab === 'database' && (
          <Space direction="vertical" size="middle" style={{ width: '100%' }}>
            {capabilities?.database_connections && (
              <Card title="支持的数据库类型" size="small">
                <Row gutter={[16, 16]}>
                  {capabilities.database_connections.map((db: any) => (
                    <Col span={8} key={db.db_type}>
                      <Card size="small" style={{ borderLeft: `3px solid ${db.builtin ? '#52c41a' : '#1890ff'}` }}>
                        <Space direction="vertical" size={2}>
                          <Space><DatabaseOutlined style={{ fontSize: 20 }} /><Text strong>{db.label}</Text>{db.builtin && <Tag color="green">内置</Tag>}</Space>
                          <Text type="secondary" style={{ fontSize: 12 }}>默认端口：{db.port || 'N/A'}</Text>
                          <Text type="secondary" style={{ fontSize: 12 }}>{db.desc}</Text>
                        </Space>
                      </Card>
                    </Col>
                  ))}
                </Row>
              </Card>
            )}
            <Card>
              <Alert type="info" showIcon style={{ marginBottom: 16 }} message="连接数据库说明"
                description="连接成功后将自动拉取表结构和前N行数据到本地分析库，之后可在SQL工作台中查询分析。" />
              <Button type="primary" size="large" icon={<PlusOutlined />} onClick={() => setDbModalVisible(true)}>新建数据库连接</Button>
            </Card>
          </Space>
        )}
        {activeTab === 'browser' && renderBrowser()}
        {activeTab === 'workbench' && renderWorkbench()}
        {activeTab === 'profile' && renderProfile()}
      </div>

      <Modal title="连接外部数据库" open={dbModalVisible} onCancel={() => setDbModalVisible(false)}
        onOk={handleDbConnect} confirmLoading={dbConnecting} okText="连接并导入" width={560}>
        <Form form={dbForm} layout="vertical" initialValues={{ db_type: 'sqlite', port: 0, table_limit: 20 }}>
          <Form.Item label="数据库类型" name="db_type" rules={[{ required: true }]}>
            <Select onChange={(v) => {
              const info = capabilities?.database_connections?.find((d: any) => d.db_type === v)
              if (info?.port) dbForm.setFieldsValue({ port: info.port })
            }} options={[
              { value: 'sqlite', label: 'SQLite (本地.db文件)' },
              { value: 'mysql', label: 'MySQL / MariaDB' },
              { value: 'postgresql', label: 'PostgreSQL' },
              { value: 'sqlserver', label: 'SQL Server' },
            ]} />
          </Form.Item>
          <Form.Item noStyle shouldUpdate={(p, c) => p.db_type !== c.db_type}>
            {({ getFieldValue }) => getFieldValue('db_type') === 'sqlite' ? (
              <Form.Item label="数据库文件路径" name="database" tooltip="服务器本地SQLite文件的绝对路径">
                <Input placeholder="如：C:/data/company.db 或 /data/audit.db" />
              </Form.Item>
            ) : (
              <>
                <Row gutter={12}>
                  <Col span={16}>
                    <Form.Item label="主机地址" name="host" rules={[{ required: true }]}><Input placeholder="如：192.168.1.100 或 localhost" /></Form.Item>
                  </Col>
                  <Col span={8}>
                    <Form.Item label="端口" name="port"><InputNumber style={{ width: '100%' }} min={1} max={65535} /></Form.Item>
                  </Col>
                </Row>
                <Form.Item label="数据库名" name="database" rules={[{ required: true }]}><Input placeholder="数据库名称" /></Form.Item>
                <Row gutter={12}>
                  <Col span={12}><Form.Item label="用户名" name="username"><Input placeholder="数据库用户名" /></Form.Item></Col>
                  <Col span={12}><Form.Item label="密码" name="password"><Input.Password placeholder="数据库密码" /></Form.Item></Col>
                </Row>
                <Form.Item label="最大导入表数" name="table_limit"><InputNumber min={1} max={100} style={{ width: '100%' }} /></Form.Item>
              </>
            )}
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}
