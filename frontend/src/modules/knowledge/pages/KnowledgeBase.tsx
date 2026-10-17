import { useState, useEffect, useCallback, useRef } from 'react'
import {
  Card,
  Button,
  Input,
  Space,
  Tag,
  Modal,
  Form,
  Select,
  message,
  Tooltip,
  Popconfirm,
  Typography,
  Progress,
  Spin,
  Switch,
} from 'antd'
import {
  PlusOutlined,
  SearchOutlined,
  EditOutlined,
  DeleteOutlined,
  EyeOutlined,
  CloudUploadOutlined,
  MessageOutlined,
  SendOutlined,
  InboxOutlined,
  FileTextOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  LoadingOutlined,
  DeleteFilled,
  FolderOpenOutlined,
} from '@ant-design/icons'
import { knowledgeAPI } from '../../../api'
import { PageHeader, DataTable, UploadCard, ErrorBoundary, EmptyState, PageSkeleton } from '../../../components/common'
import type { DataTableColumn } from '../../../components/common/DataTable'
import type { Knowledge } from '../../../types'
import styles from './KnowledgeBase.module.css'

const { Paragraph } = Typography

const CATEGORY_MAP: Record<string, { label: string; color: string }> = {
  audit_standard: { label: '审计准则', color: 'blue' },
  audit_standards: { label: '审计准则', color: 'blue' },
  law_regulation: { label: '法律法规', color: 'green' },
  laws_regulations: { label: '法律法规', color: 'green' },
  internal_control: { label: '内部控制', color: 'orange' },
  financial_management: { label: '财务管理', color: 'purple' },
  risk_management: { label: '风险管理', color: 'red' },
  case_study: { label: '典型案例', color: 'cyan' },
  typical_case: { label: '典型案例', color: 'cyan' },
  general: { label: '通用', color: 'default' },
  test: { label: '测试', color: 'default' },
  '审计准则': { label: '审计准则', color: 'blue' },
  '法律法规': { label: '法律法规', color: 'green' },
  '内部控制': { label: '内部控制', color: 'orange' },
  '财务管理': { label: '财务管理', color: 'purple' },
  '风险管理': { label: '风险管理', color: 'red' },
  '典型案例': { label: '典型案例', color: 'cyan' },
}

const CATEGORIES = [
  { value: 'audit_standard', label: '审计准则', color: 'blue' },
  { value: 'law_regulation', label: '法律法规', color: 'green' },
  { value: 'internal_control', label: '内部控制', color: 'orange' },
  { value: 'financial_management', label: '财务管理', color: 'purple' },
  { value: 'risk_management', label: '风险管理', color: 'red' },
  { value: 'case_study', label: '典型案例', color: 'cyan' },
]

// 问答消息类型
interface QAMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  sources?: Array<{ id?: string; title: string; snippet?: string; score?: number; category?: string; source_type?: string; url?: string }>
  webSources?: Array<{ id?: string; title: string; snippet?: string; score?: number; url?: string; source_type?: string; category?: string }>
  webUsed?: boolean
  timestamp: number
}

// 上传文件状态
interface UploadFileItem {
  id: string
  file: File
  status: 'pending' | 'uploading' | 'success' | 'error'
  progress: number
  error?: string
  relativePath?: string  // 文件夹上传时的相对路径（如 "法规文件/税法/增值税法.pdf"）
  folderPath?: string    // 所属文件夹路径（如 "法规文件/税法"）
}

function KnowledgeBase() {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<Knowledge[]>([])
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedCategory, setSelectedCategory] = useState<string>()
  const [modalVisible, setModalVisible] = useState(false)
  const [uploadVisible, setUploadVisible] = useState(false)
  const [editingItem, setEditingItem] = useState<Knowledge | null>(null)
  const [viewItem, setViewItem] = useState<Knowledge | null>(null)
  const [form] = Form.useForm()

  // 智能问答状态
  const [qaMessages, setQaMessages] = useState<QAMessage[]>([
    {
      id: 'welcome',
      role: 'assistant',
      content: '您好！我是知识库智能助手，您可以向我提问关于审计准则、法律法规、内部控制等方面的问题。',
      timestamp: Date.now(),
    },
  ])
  const [qaQuestion, setQaQuestion] = useState('')
  const [qaLoading, setQaLoading] = useState(false)
  const [webEnabled, setWebEnabled] = useState(false)
  const qaMessagesRef = useRef<HTMLDivElement>(null)

  // 批量文件上传状态
  const [uploadFiles, setUploadFiles] = useState<UploadFileItem[]>([])
  const [uploadDragging, setUploadDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [uploadCategory, setUploadCategory] = useState<string>()
  const [uploadResult, setUploadResult] = useState<{ created: number; skipped: number; errors: string[] } | null>(null)
  const [uploadProgress, setUploadProgress] = useState<{ completed: number; total: number } | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const folderInputRef = useRef<HTMLInputElement>(null)

  const fetchData = useCallback(async () => {
    setLoading(true)
    try {
      const response = await knowledgeAPI.getList({ limit: 100, category: selectedCategory })
      const result = response as any
      // 后端返回分页结构: { items: [], total, page, page_size }
      const itemsArray = Array.isArray(result?.items) ? result.items
        : Array.isArray(result?.data) ? result.data
        : Array.isArray(result) ? result : []
      setData(itemsArray)
    } catch (err) {
      console.error('[知识库] 加载失败:', err)
      message.error('加载知识库失败')
      setData([])
    } finally {
      setLoading(false)
    }
  }, [selectedCategory])

  useEffect(() => {
    fetchData()
  }, [fetchData])

  const handleSearch = useCallback(async () => {
    if (!searchQuery.trim()) {
      fetchData()
      return
    }
    setLoading(true)
    try {
      // 使用搜索 API（已内置 fallback: 向量搜索失败时回退到关键词搜索）
      const response = await knowledgeAPI.search({
        keyword: searchQuery,
        limit: 100,
        category: selectedCategory || null,
      })
      const result = response as any
      // 搜索返回: { total, results: [{id, title, content, category, score}] }
      const searchResults = Array.isArray(result?.results) ? result.results
        : Array.isArray(result?.items) ? result.items
        : Array.isArray(result) ? result : []
      setData(searchResults)
    } catch (err) {
      console.error('[知识库] 搜索失败:', err)
      message.error('搜索失败，请稍后重试')
      setData([])
    } finally {
      setLoading(false)
    }
  }, [searchQuery, selectedCategory, fetchData])

  const handleAdd = useCallback(() => {
    setEditingItem(null)
    form.resetFields()
    setModalVisible(true)
  }, [form])

  const handleEdit = useCallback((record: Knowledge) => {
    setEditingItem(record)
    form.setFieldsValue(record)
    setModalVisible(true)
  }, [form])

  const handleDelete = useCallback(async (id: string) => {
    try {
      await knowledgeAPI.deleteItem(id)
      message.success('删除成功')
      fetchData()
    } catch (err) {
      console.error('[知识库] 删除失败:', err)
      message.error('删除失败')
    }
  }, [fetchData])

  const handleSubmit = useCallback(async () => {
    try {
      const values = await form.validateFields()
      if (editingItem) {
        // 更新 — 对应 PUT /knowledge/items/{id}
        await knowledgeAPI.updateItem(editingItem.id, values)
        message.success('更新成功')
      } else {
        // 创建 — 对应 POST /knowledge/items
        await knowledgeAPI.create(values)
        message.success('创建成功')
      }
      setModalVisible(false)
      fetchData()
    } catch (err: any) {
      // 表单验证错误不提示
      if (err?.errorFields) return
      console.error('[知识库] 操作失败:', err)
      message.error(err?.message || '操作失败')
    }
  }, [form, editingItem, fetchData])

  // 智能问答：滚动到底部
  useEffect(() => {
    if (qaMessagesRef.current) {
      qaMessagesRef.current.scrollTop = qaMessagesRef.current.scrollHeight
    }
  }, [qaMessages])

  // 智能问答：发送问题
  const handleAskQuestion = useCallback(async () => {
    const question = qaQuestion.trim()
    if (!question || qaLoading) return

    const userMsg: QAMessage = {
      id: `user_${Date.now()}`,
      role: 'user',
      content: question,
      timestamp: Date.now(),
    }

    setQaMessages(prev => [...prev, userMsg])
    setQaQuestion('')
    setQaLoading(true)

    try {
      // 调用知识问答API
      const response = await knowledgeAPI.ask({
        question,
        category: selectedCategory || null,
        top_k: 5,
        use_web: webEnabled,
        auto_web: !webEnabled,
      }) as any

      const assistantMsg: QAMessage = {
        id: `assistant_${Date.now()}`,
        role: 'assistant',
        content: response.answer || '抱歉，我无法回答这个问题。',
        sources: response.sources || [],
        webSources: response.web_sources || [],
        webUsed: response.web_used || false,
        timestamp: Date.now(),
      }

      setQaMessages(prev => [...prev, assistantMsg])
    } catch (err) {
      console.error('[知识库] 问答失败:', err)
      const errorMsg: QAMessage = {
        id: `error_${Date.now()}`,
        role: 'assistant',
        content: '抱歉，问答服务暂时不可用，请稍后重试。',
        timestamp: Date.now(),
      }
      setQaMessages(prev => [...prev, errorMsg])
    } finally {
      setQaLoading(false)
    }
  }, [qaQuestion, qaLoading, selectedCategory, webEnabled])

  // 文件上传：处理文件选择
  const handleFileSelect = useCallback((files: FileList | File[], isFolderUpload: boolean = false) => {
    const allowedExtensions = [
      '.txt', '.md', '.json', '.csv', '.xml', '.yaml', '.yml', '.log',
      '.docx', '.doc', '.wps', '.xlsx', '.xls', '.et', '.pptx', '.ppt', '.dps',
      '.pdf',
      '.html', '.htm', '.rtf',
      '.ods', '.odt', '.odp',
      '.epub', '.mobi',
      '.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.tif', '.webp', '.gif',
      '.zip', '.rar', '.7z',
    ]
    const fileArray = Array.from(files)

    const newFiles: UploadFileItem[] = fileArray
      .filter(file => {
        const ext = '.' + file.name.split('.').pop()?.toLowerCase()
        if (!allowedExtensions.includes(ext)) {
          message.warning(`文件 ${file.name} 格式不支持`)
          return false
        }
        if (file.size > 100 * 1024 * 1024) {
          message.warning(`文件 ${file.name} 超过100MB限制`)
          return false
        }
        return true
      })
      .map(file => {
        const relativePath = (file as any).webkitRelativePath || ''
        const folderPath = relativePath ? relativePath.split('/').slice(0, -1).join('/') : ''
        return {
          id: `file_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`,
          file,
          status: 'pending' as const,
          progress: 0,
          relativePath: relativePath || file.name,
          folderPath,
        }
      })

    if (newFiles.length > 0) {
      setUploadFiles(prev => [...prev, ...newFiles])
      setUploadResult(null)
      if (isFolderUpload && newFiles.length > 0) {
        message.info(`已选择文件夹，共 ${newFiles.length} 个文件`)
      }
    }
  }, [])

  // 文件上传：拖拽事件处理
  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setUploadDragging(true)
  }, [])

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setUploadDragging(false)
  }, [])

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setUploadDragging(false)
    if (e.dataTransfer.files.length > 0) {
      handleFileSelect(e.dataTransfer.files)
    }
  }, [handleFileSelect])

  // 文件上传：点击选择文件
  const handleClickUpload = useCallback(() => {
    fileInputRef.current?.click()
  }, [])

  // 文件夹上传：点击选择文件夹
  const handleClickFolderUpload = useCallback(() => {
    folderInputRef.current?.click()
  }, [])

  const handleFileInputChange = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files?.length) {
      handleFileSelect(e.target.files, false)
      e.target.value = ''
    }
  }, [handleFileSelect])

  const handleFolderInputChange = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files?.length) {
      handleFileSelect(e.target.files, true)
      e.target.value = ''
    }
  }, [handleFileSelect])

  // 文件上传：移除文件
  const handleRemoveFile = useCallback((fileId: string) => {
    setUploadFiles(prev => prev.filter(f => f.id !== fileId))
  }, [])

  // 文件上传：执行上传（支持文件夹结构的批量上传，逐文件更新进度）
  const handleStartUpload = useCallback(async () => {
    if (uploadFiles.length === 0 || uploading) return

    setUploading(true)
    setUploadResult(null)
    setUploadProgress({ completed: 0, total: uploadFiles.filter(f => f.status === 'pending').length })

    const filesToUpload = uploadFiles.filter(f => f.status === 'pending')
    let created = 0, skipped = 0
    const errors: string[] = []
    let completedCount = 0

    try {
      // 更新所有文件为上传中状态
      setUploadFiles(prev => prev.map(f =>
        filesToUpload.some(ftu => ftu.id === f.id)
          ? { ...f, status: 'uploading' as const, progress: 0 }
          : f
      ))

      // 按文件夹路径分组上传（同一文件夹的文件一起上传，保持文件夹结构）
      const folderGroups: Record<string, UploadFileItem[]> = {}
      for (const f of filesToUpload) {
        const key = f.folderPath || '__root__'
        if (!folderGroups[key]) folderGroups[key] = []
        folderGroups[key].push(f)
      }

      for (const [folderKey, group] of Object.entries(folderGroups)) {
        const folderPath = folderKey === '__root__' ? '' : folderKey
        // 构建带 webkitRelativePath 的 FormData
        const formData = new FormData()
        for (const f of group) {
          // 使用 webkitRelativePath 作为文件名，保留文件夹结构
          if (f.relativePath && f.relativePath !== f.file.name) {
            formData.append('files', f.file, f.relativePath)
          } else {
            formData.append('files', f.file)
          }
        }
        if (uploadCategory) formData.append('category', uploadCategory)
        if (folderPath) formData.append('folder_path', folderPath)

        // 更新当前组文件进度为"上传中"
        const groupIds = new Set(group.map(f => f.id))
        setUploadFiles(prev => prev.map(f =>
          groupIds.has(f.id)
            ? { ...f, status: 'uploading' as const, progress: 10 }
            : f
        ))

        try {
          const response = await knowledgeAPI.uploadFiles(
            group.map(f => f.file),
            uploadCategory,
            {
              folderPath,
              onProgress: (pct) => {
                setUploadFiles(prev => prev.map(f =>
                  groupIds.has(f.id)
                    ? { ...f, progress: Math.min(pct, 90) }
                    : f
                ))
              },
            }
          ) as any

          created += response.created || 0
          skipped += response.skipped || 0
          errors.push(...(response.errors || []))

          // 根据后端返回的 items 更新每个文件的状态
          const responseItems = response.items || []
          const statusMap: Record<string, { status: string; reason?: string }> = {}
          for (const item of responseItems) {
            statusMap[item.filename] = { status: item.status, reason: item.reason }
          }

          setUploadFiles(prev => prev.map(f => {
            if (!groupIds.has(f.id)) return f
            const lookupKey = f.relativePath || f.file.name
            const itemStatus = statusMap[lookupKey] || statusMap[f.file.name]
            if (itemStatus?.status === 'created') {
              return { ...f, status: 'success' as const, progress: 100 }
            } else if (itemStatus?.status === 'error') {
              return { ...f, status: 'error' as const, error: itemStatus.reason || '上传失败' }
            } else if (itemStatus?.status === 'skipped') {
              return { ...f, status: 'error' as const, error: itemStatus.reason || '已跳过' }
            }
            // 没有匹配的按成功处理
            return { ...f, status: 'success' as const, progress: 100 }
          }))
        } catch (err: any) {
          // 整组上传失败
          setUploadFiles(prev => prev.map(f =>
            groupIds.has(f.id)
              ? { ...f, status: 'error' as const, error: err?.message || '上传失败' }
              : f
          ))
        }

        completedCount += group.length
        setUploadProgress({ completed: completedCount, total: filesToUpload.length })
      }

      setUploadResult({ created, skipped, errors })
      if (created > 0) {
        message.success(`上传完成：成功 ${created} 个${skipped > 0 ? `，跳过 ${skipped} 个` : ''}`)
      } else if (skipped > 0) {
        message.warning(`上传完成：全部跳过（${skipped} 个）`)
      }

      // 刷新列表
      fetchData()
    } catch (err: any) {
      console.error('[知识库] 上传失败:', err)
      message.error('上传失败，请稍后重试')
    } finally {
      setUploading(false)
    }
  }, [uploadFiles, uploading, uploadCategory, fetchData])

  // 文件上传：清空文件列表
  const handleClearFiles = useCallback(() => {
    setUploadFiles([])
    setUploadResult(null)
    setUploadProgress(null)
  }, [])

  // 格式化文件大小
  const formatFileSize = (bytes: number): string => {
    if (bytes < 1024) return bytes + ' B'
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
    return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
  }

  const columns: DataTableColumn<Knowledge>[] = [
    {
      title: '标题',
      dataIndex: 'title',
      key: 'title',
      ellipsis: true,
      render: (text: string) => <strong>{text}</strong>,
    },
    {
      title: '分类',
      dataIndex: 'category',
      key: 'category',
      width: 120,
      render: (category: string) => {
        const cat = CATEGORY_MAP[category]
        return <Tag color={cat?.color || 'default'}>{cat?.label || category}</Tag>
      },
    },
    {
      title: '标签',
      dataIndex: 'tags',
      key: 'tags',
      width: 200,
      render: (tags: string[]) => (
        <>
          {Array.isArray(tags) &&
            tags.slice(0, 3).map((tag) => (
              <Tag key={tag} style={{ marginBottom: 2 }}>
                {tag}
              </Tag>
            ))}
        </>
      ),
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 160,
      render: (text: string) => text ? new Date(text).toLocaleString() : '-',
    },
    {
      title: '操作',
      key: 'action',
      width: 150,
      fixed: 'right' as const,
      render: (_: unknown, record: Knowledge) => (
        <Space size="small">
          <Tooltip title="查看">
            <Button
              type="link"
              size="small"
              icon={<EyeOutlined />}
              onClick={() => setViewItem(record)}
            />
          </Tooltip>
          <Tooltip title="编辑">
            <Button
              type="link"
              size="small"
              icon={<EditOutlined />}
              onClick={() => handleEdit(record)}
            />
          </Tooltip>
          <Popconfirm title="确认删除?" onConfirm={() => handleDelete(record.id)}>
            <Tooltip title="删除">
              <Button type="link" size="small" danger icon={<DeleteOutlined />} />
            </Tooltip>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  if (loading && data.length === 0) {
    return <PageSkeleton layout="cards" headerTitle="知识库" />
  }

  return (
    <ErrorBoundary>
      <div className={styles.container}>
        <PageHeader
          title="知识库管理"
          subtitle="管理审计准则、法律法规、内部控制等知识内容"
          extra={
            <Space>
              <Button icon={<CloudUploadOutlined />} onClick={() => setUploadVisible(true)}>
                批量上传
              </Button>
              <Button type="primary" icon={<PlusOutlined />} onClick={handleAdd}>
                新建知识
              </Button>
            </Space>
          }
        />

        <Card className={styles.filterCard}>
          <Space>
            <Input
              placeholder="搜索知识库..."
              prefix={<SearchOutlined />}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onPressEnter={handleSearch}
              style={{ width: 300 }}
              allowClear
            />
            <Select
              placeholder="选择分类"
              style={{ width: 150 }}
              allowClear
              value={selectedCategory}
              onChange={setSelectedCategory}
              options={CATEGORIES}
            />
            <Button type="primary" icon={<SearchOutlined />} onClick={handleSearch}>
              搜索
            </Button>
          </Space>
        </Card>

        {/* 功能区块：智能问答 + 批量上传 */}
        <div className={styles.featureSection}>
          {/* 智能问答面板 */}
          <Card
            className={styles.featureCard}
            title={
              <div className={styles.featureCardTitle}>
                <MessageOutlined style={{ color: '#52c41a' }} />
                智能问答
              </div>
            }
            size="small"
          >
            <div className={styles.qaPanel}>
              <div className={styles.qaMessages} ref={qaMessagesRef}>
                {qaMessages.map((msg) => (
                  <div
                    key={msg.id}
                    className={`${styles.qaMessage} ${msg.role === 'user' ? styles.qaMessageUser : ''}`}
                  >
                    <div className={`${styles.qaAvatar} ${msg.role === 'user' ? styles.qaAvatarUser : styles.qaAvatarBot}`}>
                      {msg.role === 'user' ? '我' : 'AI'}
                    </div>
                    <div className={`${styles.qaBubble} ${msg.role === 'user' ? styles.qaBubbleUser : styles.qaBubbleBot}`}>
                      <div style={{ whiteSpace: 'pre-wrap' }}>{msg.content}</div>
                      {msg.webUsed && (
                        <div style={{ marginTop: 8 }}>
                          <Tag color="blue" className={styles.webTag}>🌐 已使用网络搜索</Tag>
                        </div>
                      )}
                      {(() => {
                        const allSources = [
                          ...(msg.sources || []),
                          ...(msg.webSources || []),
                        ];
                        if (allSources.length === 0) return null;
                        return (
                          <div className={styles.qaSources}>
                            <div className={styles.qaSourceTitle}>参考来源：</div>
                            {allSources.slice(0, 5).map((source, idx) => {
                              const isWeb = source.source_type === 'web' || !!source.url;
                              return (
                                <div key={idx} className={`${styles.qaSourceItem} ${isWeb ? styles.sourceWeb : ''}`}>
                                  <span className={styles.sourceIcon}>{isWeb ? '🌐' : '📚'}</span>
                                  {!isWeb && source.category && (
                                    <Tag color={CATEGORY_MAP[source.category]?.color || 'default'} style={{ marginRight: 4, fontSize: 10 }}>
                                      {CATEGORY_MAP[source.category]?.label || source.category}
                                    </Tag>
                                  )}
                                  {isWeb && source.url ? (
                                    <a href={source.url} target="_blank" rel="noopener noreferrer" className={styles.sourceLink}>
                                      {source.title}
                                    </a>
                                  ) : (
                                    <span>{source.title}</span>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        );
                      })()}
                    </div>
                  </div>
                ))}
                {qaLoading && (
                  <div className={styles.qaMessage}>
                    <div className={`${styles.qaAvatar} ${styles.qaAvatarBot}`}>AI</div>
                    <div className={`${styles.qaBubble} ${styles.qaBubbleBot}`}>
                      <div className={styles.qaLoading}>
                        <LoadingOutlined />
                        {webEnabled ? '正在联网搜索并生成回答...' : '正在思考...'}
                      </div>
                    </div>
                  </div>
                )}
              </div>
              <div className={styles.qaInputArea}>
                <div className={styles.webToggle}>
                  <Switch
                    checked={webEnabled}
                    onChange={setWebEnabled}
                    size="small"
                    disabled={qaLoading}
                  />
                  <span className={styles.webToggleText}>🔍 联网搜索</span>
                </div>
                <Input
                  className={styles.qaInput}
                  placeholder="输入您的问题..."
                  value={qaQuestion}
                  onChange={(e) => setQaQuestion(e.target.value)}
                  onPressEnter={handleAskQuestion}
                  disabled={qaLoading}
                />
                <Button
                  type="primary"
                  icon={<SendOutlined />}
                  onClick={handleAskQuestion}
                  loading={qaLoading}
                  disabled={!qaQuestion.trim()}
                >
                  发送
                </Button>
              </div>
            </div>
          </Card>

          {/* 批量文件上传区 */}
          <Card
            className={styles.featureCard}
            title={
              <div className={styles.featureCardTitle}>
                <CloudUploadOutlined style={{ color: '#1890ff' }} />
                批量文件上传
              </div>
            }
            size="small"
            extra={
              uploadFiles.length > 0 && (
                <Button type="link" size="small" onClick={handleClearFiles} danger>
                  清空
                </Button>
              )
            }
          >
            <div className={styles.uploadPanel}>
              {/* 拖拽上传区域 */}
              <div
                className={`${styles.uploadDropzone} ${uploadDragging ? styles.uploadDropzoneActive : ''}`}
                onDragOver={handleDragOver}
                onDragLeave={handleDragLeave}
                onDrop={handleDrop}
                onClick={handleClickUpload}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  className={styles.uploadFileInput}
                  multiple
                  accept=".txt,.md,.json,.csv,.xml,.docx,.doc,.xlsx,.xls,.pptx,.ppt,.pdf,.html,.htm,.rtf,.ods,.odt,.odp,.epub"
                  onChange={handleFileInputChange}
                />
                {/* 文件夹上传隐藏 input */}
                <input
                  ref={folderInputRef}
                  type="file"
                  className={styles.uploadFileInput}
                  multiple
                  // @ts-expect-error webkitdirectory 非标准属性
                  webkitdirectory=""
                  directory=""
                  onChange={handleFolderInputChange}
                />
                <InboxOutlined className={styles.uploadIcon} />
                <div className={styles.uploadText}>点击或拖拽文件到此区域上传</div>
                <div className={styles.uploadHint}>
                  支持 TXT/MD/JSON/CSV/XML/DOCX/XLSX/PPTX/PDF/HTML/RTF/ODS/ODT/ODP/EPUB/图片 格式，单个文件不超过 100MB
                </div>
                <div style={{ marginTop: 8 }}>
                  <Button
                    size="small"
                    icon={<FolderOpenOutlined />}
                    onClick={(e) => {
                      e.stopPropagation()
                      handleClickFolderUpload()
                    }}
                  >
                    上传文件夹
                  </Button>
                </div>
              </div>

              {/* 分类选择 */}
              {uploadFiles.length > 0 && (
                <div style={{ marginTop: 12 }}>
                  <Select
                    placeholder="选择上传分类（可选）"
                    style={{ width: '100%' }}
                    allowClear
                    value={uploadCategory}
                    onChange={setUploadCategory}
                    options={CATEGORIES}
                  />
                </div>
              )}

              {/* 文件列表 */}
              {uploadFiles.length > 0 && (
                <div className={styles.uploadFileList}>
                  {/* 上传进度汇总 */}
                  {uploading && uploadProgress && (
                    <div className={styles.uploadBatchProgress}>
                      <Progress
                        percent={Math.round((uploadProgress.completed / uploadProgress.total) * 100)}
                        size="small"
                        status="active"
                        format={() => `${uploadProgress.completed}/${uploadProgress.total}`}
                      />
                    </div>
                  )}
                  {uploadFiles.map((fileItem) => (
                    <div key={fileItem.id} className={styles.uploadFileItem}>
                      <div className={styles.uploadFileInfo}>
                        <div className={styles.uploadFileName}>
                          {fileItem.folderPath ? (
                            <FolderOpenOutlined style={{ marginRight: 6, color: '#fa8c16' }} />
                          ) : (
                            <FileTextOutlined style={{ marginRight: 6 }} />
                          )}
                          {fileItem.relativePath || fileItem.file.name}
                        </div>
                        <div className={styles.uploadFileSize}>
                          {formatFileSize(fileItem.file.size)}
                          {fileItem.folderPath && (
                            <Tag color="orange" style={{ marginLeft: 6, fontSize: 10 }}>{fileItem.folderPath}</Tag>
                          )}
                        </div>
                        {fileItem.status === 'uploading' && (
                          <Progress
                            className={styles.uploadProgress}
                            percent={fileItem.progress}
                            size="small"
                            status="active"
                          />
                        )}
                        {fileItem.status === 'error' && fileItem.error && (
                          <div style={{ fontSize: 11, color: '#ff4d4f' }}>{fileItem.error}</div>
                        )}
                      </div>
                      <div className={styles.uploadStatus}>
                        {fileItem.status === 'pending' && (
                          <Button
                            type="text"
                            size="small"
                            danger
                            icon={<DeleteFilled />}
                            onClick={() => handleRemoveFile(fileItem.id)}
                            disabled={uploading}
                          />
                        )}
                        {fileItem.status === 'uploading' && <Spin size="small" />}
                        {fileItem.status === 'success' && (
                          <CheckCircleOutlined style={{ color: '#52c41a', fontSize: 18 }} />
                        )}
                        {fileItem.status === 'error' && (
                          <CloseCircleOutlined style={{ color: '#ff4d4f', fontSize: 18 }} />
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* 上传结果 */}
              {uploadResult && (
                <div className={`${styles.uploadResult} ${uploadResult.errors.length > 0 ? styles.uploadResultError : ''}`}>
                  <div>
                    <CheckCircleOutlined style={{ color: '#52c41a', marginRight: 4 }} />
                    上传完成：成功 {uploadResult.created} 个，跳过 {uploadResult.skipped} 个
                  </div>
                  {uploadResult.errors.length > 0 && (
                    <div style={{ marginTop: 8, fontSize: 12, color: '#ff4d4f' }}>
                      {uploadResult.errors.slice(0, 3).map((err, idx) => (
                        <div key={idx}>• {err}</div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* 操作按钮 */}
              {uploadFiles.length > 0 && uploadFiles.some(f => f.status === 'pending') && (
                <div className={styles.uploadActions}>
                  <Button onClick={handleClearFiles} disabled={uploading}>
                    取消
                  </Button>
                  <Button
                    type="primary"
                    icon={<CloudUploadOutlined />}
                    onClick={handleStartUpload}
                    loading={uploading}
                  >
                    开始上传 ({uploadFiles.filter(f => f.status === 'pending').length} 个文件
                    {uploadFiles.filter(f => f.status === 'pending' && f.folderPath).length > 0 &&
                      `，${uploadFiles.filter(f => f.status === 'pending' && f.folderPath).length} 个来自文件夹`})
                  </Button>
                </div>
              )}
            </div>
          </Card>
        </div>

        {!loading && data.length === 0 ? (
          <EmptyState
            description="暂无知识库数据"
            actionText="新建知识"
            onAction={handleAdd}
          />
        ) : (
          <DataTable
            columns={columns}
            data={data}
            loading={loading}
            rowKey="id"
            scroll={{ x: 1200, y: 'calc(100vh - 360px)' }}
            pagination={{ pageSize: 10, showSizeChanger: true, showTotal: (total: number) => `共 ${total} 条` }}
          />
        )}

        <Modal
          title={editingItem ? '编辑知识' : '新建知识'}
          open={modalVisible}
          onOk={handleSubmit}
          onCancel={() => setModalVisible(false)}
          width={600}
        >
          <Form form={form} layout="vertical">
            <Form.Item
              name="title"
              label="标题"
              rules={[{ required: true, message: '请输入标题' }]}
            >
              <Input placeholder="请输入知识标题" />
            </Form.Item>
            <Form.Item
              name="category"
              label="分类"
              rules={[{ required: true, message: '请选择分类' }]}
            >
              <Select placeholder="选择分类" options={CATEGORIES} />
            </Form.Item>
            <Form.Item name="content" label="内容" rules={[{ required: true, message: '请输入内容' }]}>
              <Input.TextArea rows={6} placeholder="请输入知识内容" />
            </Form.Item>
            <Form.Item name="tags" label="标签">
              <Select mode="tags" placeholder="输入标签并回车" />
            </Form.Item>
          </Form>
        </Modal>

        <Modal
          title={viewItem?.title}
          open={!!viewItem}
          onCancel={() => setViewItem(null)}
          footer={null}
          width={600}
        >
          {viewItem && (
            <div>
              <Paragraph>
                <strong>分类：</strong>
                <Tag color={CATEGORY_MAP[viewItem.category]?.color || 'default'}>
                  {CATEGORY_MAP[viewItem.category]?.label || viewItem.category}
                </Tag>
              </Paragraph>
              <Paragraph>
                <strong>标签：</strong>
                {viewItem.tags?.map((tag) => (
                  <Tag key={tag}>{tag}</Tag>
                ))}
              </Paragraph>
              <Paragraph>
                <strong>创建时间：</strong>
                {viewItem.created_at ? new Date(viewItem.created_at).toLocaleString() : '-'}
              </Paragraph>
              <Paragraph style={{ whiteSpace: 'pre-wrap' }}>{viewItem.content}</Paragraph>
            </div>
          )}
        </Modal>

        <Modal
          title="批量上传知识"
          open={uploadVisible}
          onCancel={() => setUploadVisible(false)}
          footer={null}
          width={500}
        >
          <UploadCard
            accept=".txt,.md,.json,.csv,.xml,.docx,.doc,.xlsx,.xls,.pptx,.ppt,.pdf,.html,.htm,.rtf,.ods,.odt,.odp,.epub"
            maxSize={20}
            onFilesReady={(files: File[]) => {
              message.info(`已选择 ${files.length} 个文件，批量上传功能需要后端支持`)
              setUploadVisible(false)
            }}
          />
        </Modal>
      </div>
    </ErrorBoundary>
  )
}

export default KnowledgeBase
