import { useState, useEffect, useRef } from 'react'
import {
  Card,
  Button,
  Space,
  Modal,
  Form,
  Input,
  Select,
  message,
  Tabs,
  TabsProps,
  Upload,
  Progress,
  List,
  Tag,
  Alert,
  Collapse,
} from 'antd'
import {
  PlusOutlined,
  PlayCircleOutlined,
  FileTextOutlined,
  SyncOutlined,
  UploadOutlined,
  InboxOutlined,
  FileDoneOutlined,
  FileSearchOutlined,
  PartitionOutlined,
  AuditOutlined,
} from '@ant-design/icons'
import { auditAPI, documentAPI } from '../../../api'
import { useAuditStore } from '../../../stores/audit'
import type {
  AuditProject,
  AuditIssue,
  AuditFolderPlan,
  AuditTypeClassification,
  AuditFolderSpec,
} from '../../../types'
import { AUDIT_TYPE_OPTIONS } from '../../../types'
import { PageHeader, DataTable, StatusTag, PageSkeleton } from '../../../components/common'
import { formatDate } from '../../../utils/helpers'
import type { DataTableColumn } from '../../../components/common/DataTable'
import NoticeEditorModal from '../components/NoticeEditorModal'
import ImplementationPlanModal from '../components/ImplementationPlanModal'
import styles from './Projects.module.css'

const { TextArea } = Input
const { Dragger } = Upload

interface UploadedFile {
  uid: string
  name: string
  status: 'uploading' | 'done' | 'error'
  percent?: number
  response?: any
  error?: string
}

export default function Projects() {
  const [loading, setLoading] = useState(false)
  const [data, setData] = useState<AuditProject[]>([])
  const [issues] = useState<AuditIssue[]>([])
  const [modalVisible, setModalVisible] = useState(false)
  const [selectedProjectKeys, setSelectedProjectKeys] = useState<React.Key[]>([])
  const [selectedIssueKeys, setSelectedIssueKeys] = useState<React.Key[]>([])
  const [form] = Form.useForm()
  const { setProjects } = useAuditStore()
  // 分页状态
  const [pagination, setPagination] = useState({ page: 1, page_size: 10, total: 0 })
  // 审计通知书弹窗状态
  const [noticeModalOpen, setNoticeModalOpen] = useState(false)
  const [noticeProject, setNoticeProject] = useState<{ id: string; name: string } | undefined>(undefined)
  // 实施方案弹窗状态
  const [planModalOpen, setPlanModalOpen] = useState(false)
  const [planProject, setPlanProject] = useState<{ id: string; name: string; description?: string } | undefined>(undefined)
  // 资料上传弹窗状态
  const [uploadModalOpen, setUploadModalOpen] = useState(false)
  const [uploadProject, setUploadProject] = useState<{ id: string; name: string } | undefined>(undefined)
  const [uploadProjectType, setUploadProjectType] = useState<string | null>(null)
  const [uploadedFiles, setUploadedFiles] = useState<UploadedFile[]>([])
  const [_uploading, _setUploading] = useState(false)
  // 项目文档列表状态
  const [projectDocs, setProjectDocs] = useState<any[]>([])
  const [docsLoading, setDocsLoading] = useState(false)
  // 新建项目：类型自动识别与目录规划预览
  const [detectedType, setDetectedType] = useState<AuditTypeClassification | null>(null)
  const [planPreview, setPlanPreview] = useState<AuditFolderPlan | null>(null)
  const [classifying, setClassifying] = useState(false)
  const classifyTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  // 整理资料状态
  const [organizing, setOrganizing] = useState(false)

  useEffect(() => {
    fetchProjects()
  }, [pagination.page, pagination.page_size])

  // 系统自动识别到类型后，若用户尚未手动选择，则自动填入
  useEffect(() => {
    if (detectedType && !form.getFieldValue('audit_type')) {
      form.setFieldValue('audit_type', detectedType.type_key)
    }
  }, [detectedType])

  const fetchProjects = async () => {
    setLoading(true)
    try {
      const response = await auditAPI.list({ page: pagination.page, page_size: pagination.page_size })
      const result = response as any
      // 后端返回分页结构: { items: [], total, page, page_size }
      const projectsArray = Array.isArray(result?.items) ? result.items
        : Array.isArray(result?.data) ? result.data
        : Array.isArray(result) ? result : []
      const total = result?.total ?? result?.meta?.total ?? projectsArray.length
      setData(projectsArray)
      setProjects(projectsArray)
      setPagination(prev => ({ ...prev, total }))
    } catch (err) {
      console.error('[审计项目] 获取项目列表失败:', err)
      message.error('获取项目列表失败')
      setData([])
    } finally {
      setLoading(false)
    }
  }

  // 根据填报信息实时预识别审计类型并预览目录规划（防抖）
  const runClassifyPreview = (vals: any) => {
    if (classifyTimer.current) clearTimeout(classifyTimer.current)
    classifyTimer.current = setTimeout(async () => {
      const name = vals?.name || form.getFieldValue('name') || ''
      const description = vals?.description || form.getFieldValue('description') || ''
      const audit_object = vals?.audit_object || form.getFieldValue('audit_object') || ''
      const audit_scope = vals?.audit_scope || form.getFieldValue('audit_scope') || ''
      if (!name && !description && !audit_object && !audit_scope) {
        setDetectedType(null)
        setPlanPreview(null)
        return
      }
      setClassifying(true)
      try {
        const res = await auditAPI.classify({
          name, description, audit_object, audit_scope,
        }) as any
        const data = res?.data ?? res
        setDetectedType(data?.classification ?? null)
        setPlanPreview(data?.folder_plan ?? null)
      } catch {
        setDetectedType(null)
        setPlanPreview(null)
      } finally {
        setClassifying(false)
      }
    }, 400)
  }

  const handleCreateProject = async () => {
    try {
      const values = await form.validateFields()
      // 若用户未手动指定类型，则沿用系统自动识别结果
      const auditType = values.audit_type || detectedType?.type_key || null
      const newProject = await auditAPI.create({
        name: values.name,
        description: values.description || '',
        audit_type: auditType,
        audit_object: values.audit_object || null,
        audit_period: values.audit_period || null,
        audit_scope: values.audit_scope || null,
      })
      message.success('项目创建成功')
      setModalVisible(false)
      setDetectedType(null)
      setPlanPreview(null)
      form.resetFields()
      fetchProjects()
      // 创建成功后弹出审计通知书编辑弹窗
      const projectData = (newProject as any)?.data ?? newProject
      setNoticeProject({ id: projectData?.id || '', name: projectData?.name || values.name })
      setNoticeModalOpen(true)
    } catch (err: any) {
      if (err?.errorFields) return
      console.error('[审计项目] 创建失败:', err)
      message.error(err?.message || '创建失败')
    }
  }

  // 整理（自动归类 + 规范命名）当前项目的上传资料
  const handleOrganizeDocs = async () => {
    if (!uploadProject?.id) return
    setOrganizing(true)
    try {
      const res = await auditAPI.organize(uploadProject.id, { dry_run: false }) as any
      const data = res?.data ?? res
      const organized = data?.organized ?? 0
      message.success(`已自动归类/规范命名 ${organized} 个资料${data?.unmatched?.length ? `，${data.unmatched.length} 个待人工归类` : ''}`)
      await fetchProjectDocs(uploadProject.id)
    } catch (err: any) {
      message.error(err?.message || '资料整理失败')
    } finally {
      setOrganizing(false)
    }
  }

  const handleBatchDeleteProjects = async (keys: React.Key[]) => {
    try {
      // 逐个删除（后端无批量删除端点）
      await Promise.all(keys.map(id => auditAPI.delete(id as string)))
      message.success(`成功删除 ${keys.length} 个项目`)
      setSelectedProjectKeys([])
      fetchProjects()
    } catch (err) {
      console.error('[审计项目] 批量删除失败:', err)
      message.error('批量删除失败')
    }
  }

  const handleGenerateNotification = (record: AuditProject) => {
    // 打开审计通知书编辑弹窗
    setNoticeProject({ id: record.id, name: record.name })
    setNoticeModalOpen(true)
  }

  const handleGeneratePlan = (record: AuditProject) => {
    setPlanProject({ id: record.id, name: record.name, description: record.description })
    setPlanModalOpen(true)
  }

  const handleUploadDocs = async (record: AuditProject) => {
    setUploadProject({ id: record.id, name: record.name })
    setUploadProjectType(record.audit_type ?? null)
    setUploadedFiles([])
    setUploadModalOpen(true)
    await fetchProjectDocs(record.id)
  }

  const fetchProjectDocs = async (projectId: string) => {
    setDocsLoading(true)
    try {
      const res = await documentAPI.listProjectDocuments(projectId) as any
      const docs = res?.data?.items || res?.items || (Array.isArray(res) ? res : [])
      setProjectDocs(Array.isArray(docs) ? docs : [])
    } catch {
      setProjectDocs([])
    } finally {
      setDocsLoading(false)
    }
  }

  const handleUpload = async (options: any) => {
    const { file, onSuccess, onError, onProgress } = options
    if (!uploadProject?.id) {
      onError(new Error('项目ID不存在'))
      return
    }

    const uid = file.uid
    setUploadedFiles(prev => [...prev, { uid, name: file.name, status: 'uploading', percent: 0 }])

    const formData = new FormData()
    formData.append('files', file)
    formData.append('project_id', uploadProject.id)
    formData.append('auto_extract_zip', 'true')

    try {
      const res = await documentAPI.uploadBatch(formData, {
        onUploadProgress: (e: any) => {
          const percent = e.total ? Math.round((e.loaded / e.total) * 100) : 0
          setUploadedFiles(prev => prev.map(f => f.uid === uid ? { ...f, percent } : f))
          onProgress?.({ percent })
        },
      })
      setUploadedFiles(prev => prev.map(f => f.uid === uid ? { ...f, status: 'done', percent: 100, response: res } : f))
      onSuccess?.(res, file)
      message.success(`${file.name} 上传成功`)
      if (uploadProject?.id) await fetchProjectDocs(uploadProject.id)
    } catch (err: any) {
      setUploadedFiles(prev => prev.map(f => f.uid === uid ? { ...f, status: 'error', error: err?.message || '上传失败' } : f))
      onError?.(err)
      message.error(`${file.name} 上传失败`)
    }
  }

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

  const beforeUpload = (file: File) => {
    const ext = '.' + file.name.split('.').pop()?.toLowerCase()
    if (!allowedExtensions.includes(ext)) {
      message.warning(`不支持的文件格式: ${file.name}`)
      return Upload.LIST_IGNORE
    }
    if (file.size > 100 * 1024 * 1024) {
      message.warning(`文件过大(>100MB): ${file.name}`)
      return Upload.LIST_IGNORE
    }
    return true
  }

  const projectColumns: DataTableColumn<AuditProject>[] = [
    {
      title: '项目名称',
      dataIndex: 'name',
      key: 'name',
      ellipsis: true,
        render: (text: string, record: AuditProject) => (
          <Space direction="vertical" size={0}>
            <Space size={6}>
              <strong>{text}</strong>
              {record.audit_type && (
                <Tag color="blue" style={{ marginInlineEnd: 0 }}>
                  {AUDIT_TYPE_OPTIONS.find((t) => t.key === record.audit_type)?.name || record.audit_type}
                </Tag>
              )}
            </Space>
            <span style={{ fontSize: 12, color: '#8c8c8c' }}>{record.description}</span>
          </Space>
        ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => <StatusTag status={status} />,
    },
    {
      title: '问题数',
      dataIndex: 'issue_count',
      key: 'issue_count',
      width: 80,
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 160,
      render: (text: string) => formatDate(text),
    },
    {
      title: '操作',
      key: 'action',
      width: 340,
      render: (_: unknown, record: AuditProject) => (
        <Space>
          <Button
            type="link"
            size="small"
            icon={<PlayCircleOutlined />}
            disabled={record.status === 'completed'}
          >
            分析
          </Button>
          <Button
            type="link"
            size="small"
            icon={<UploadOutlined />}
            onClick={() => handleUploadDocs(record)}
          >
            上传资料
          </Button>
          <Button
            type="link"
            size="small"
            icon={<FileTextOutlined />}
            onClick={() => handleGenerateNotification(record)}
          >
            生成通知
          </Button>
          <Button
            type="link"
            size="small"
            icon={<FileSearchOutlined />}
            onClick={() => handleGeneratePlan(record)}
          >
            生成方案
          </Button>
        </Space>
      ),
    },
  ]

  const issueColumns: DataTableColumn<AuditIssue>[] = [
    {
      title: '问题标题',
      dataIndex: 'title',
      key: 'title',
      ellipsis: true,
    },
    {
      title: '分类',
      dataIndex: 'category',
      key: 'category',
      width: 120,
    },
    {
      title: '严重程度',
      dataIndex: 'severity',
      key: 'severity',
      width: 100,
      render: (severity: string) => <StatusTag status={severity} />,
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => <StatusTag status={status} />,
    },
  ]

  const tabs: TabsProps['items'] = [
    {
      key: 'projects',
      label: '审计项目',
      children: (
        <Card>
          <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'flex-end' }}>
            <Space>
              {selectedProjectKeys.length > 0 && (
                <Space>
                  <span>已选择 {selectedProjectKeys.length} 项</span>
                  <Button danger size="small" onClick={() => handleBatchDeleteProjects(selectedProjectKeys)}>
                    批量删除
                  </Button>
                </Space>
              )}
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={() => setModalVisible(true)}
              >
                新建项目
              </Button>
            </Space>
          </div>
          <DataTable<AuditProject>
            columns={projectColumns}
            data={data}
            loading={loading}
            rowSelection={{
              selectedRowKeys: selectedProjectKeys,
              onChange: (keys) => setSelectedProjectKeys(keys),
            }}
            pagination={{
              current: pagination.page,
              pageSize: pagination.page_size,
              total: pagination.total,
              showSizeChanger: true,
              showQuickJumper: true,
              showTotal: (total: number) => `共 ${total} 条`,
              onChange: (page: number, pageSize: number) => {
                setPagination(prev => ({ ...prev, page, page_size: pageSize }))
              },
            }}
          />
        </Card>
      ),
    },
    {
      key: 'issues',
      label: '审计问题',
      children: (
        <Card>
          <DataTable<AuditIssue>
            columns={issueColumns}
            data={issues}
            loading={loading}
            rowSelection={{
              selectedRowKeys: selectedIssueKeys,
              onChange: (keys) => setSelectedIssueKeys(keys),
            }}
            pagination={{
              pageSize: 10,
              showSizeChanger: true,
              showQuickJumper: true,
              showTotal: (total: number) => `共 ${total} 条`,
            }}
          />
        </Card>
      ),
    },
  ]

  if (loading) {
    return <PageSkeleton layout="table" headerTitle="审计分析" />
  }

  return (
    <div className={styles.container}>
      <PageHeader
        title="审计分析"
        extra={
          <Button icon={<SyncOutlined />} onClick={fetchProjects}>
            刷新
          </Button>
        }
      />

      <div className={styles.section}>
        <Card>
          <Tabs items={tabs} defaultActiveKey="projects" />
        </Card>
      </div>

      <Modal
        title="新建审计项目"
        open={modalVisible}
        onOk={handleCreateProject}
        onCancel={() => setModalVisible(false)}
        width={600}
      >
        <Form
          form={form}
          layout="vertical"
          onValuesChange={(_, all) => runClassifyPreview(all)}
        >
          <Form.Item
            name="name"
            label="项目名称"
            rules={[{ required: true, message: '请输入项目名称' }]}
          >
            <Input placeholder="例如：XX区2025年度预算执行及决算草案审计" />
          </Form.Item>
          <Form.Item name="description" label="项目描述">
            <TextArea rows={3} placeholder="请输入项目背景、目标等描述" />
          </Form.Item>

          {/* 审计类型自动识别 */}
          <Form.Item label="审计项目类型">
            <Space wrap>
              {classifying && <Tag icon={<SyncOutlined spin />} color="processing">识别中…</Tag>}
              {detectedType && (
                <Tag icon={<AuditOutlined />} color="blue">
                  系统识别：{detectedType.type_name}
                  {/* `confidence` 是关键词权重份额（`app/services/project_setup.py:323`），不是概率：
                      只命中 2 个词、其余类型一个没中，它就等于 100%。以前这里印「可信度 100%」，
                      等于把"没有竞争者"说成"有把握"（N112 同族）。改成把依据本身摆出来。 */}
                  {detectedType.method === 'rule_based' && detectedType.reasons?.length
                    ? `（按 ${detectedType.reasons.length} 个关键词判定：${detectedType.reasons.join('、')}）`
                    : detectedType.method === 'llm' && detectedType.llm_reasons?.length
                      ? `（模型判断：${detectedType.llm_reasons.join('、')}）`
                      : ''}
                </Tag>
              )}
            </Space>
          </Form.Item>
          <Form.Item
            name="audit_type"
            label="确认/调整审计类型"
            tooltip="系统将根据名称、描述、被审计对象自动识别，您可在此确认或调整"
          >
            <Select
              allowClear
              placeholder="系统将自动识别，也可手动指定"
              options={AUDIT_TYPE_OPTIONS.map((t) => ({ value: t.key, label: t.name }))}
            />
          </Form.Item>

          <Form.Item name="audit_object" label="被审计单位/对象">
            <Input placeholder="例如：XX区财政局" />
          </Form.Item>
          <Form.Item name="audit_period" label="审计期间">
            <Input placeholder="例如：2025年度" />
          </Form.Item>
          <Form.Item name="audit_scope" label="审计范围">
            <TextArea rows={2} placeholder="例如：本级预算执行、决算草案及相关单位" />
          </Form.Item>

          {/* 目录规划预览 */}
          {planPreview && (
            <Form.Item label="标准资料 / 成果目录规划（预览）">
              <Collapse
                size="small"
                items={[
                  {
                    key: 'materials',
                    label: `标准审计材料（${planPreview.material_folders.length} 类）`,
                    children: (
                      <Space wrap>
                        {planPreview.material_folders.map((f: AuditFolderSpec) => (
                          <Tag key={f.code}>{f.name}</Tag>
                        ))}
                      </Space>
                    ),
                  },
                  {
                    key: 'results',
                    label: `成果文件夹（${planPreview.result_folders.length} 类）`,
                    children: (
                      <Space wrap>
                        {planPreview.result_folders.map((f: AuditFolderSpec) => (
                          <Tag key={f.code} color="green">{f.name}</Tag>
                        ))}
                      </Space>
                    ),
                  },
                ]}
              />
            </Form.Item>
          )}

          <Form.Item
            name="fiscalYear"
            label="财政年度"
          >
            <Select placeholder="请选择财政年度">
              {Array.from({ length: 5 }, (_, i) => {
                const year = new Date().getFullYear() - 2 + i
                return <Select.Option key={year} value={year}>{year}</Select.Option>
              })}
            </Select>
          </Form.Item>
          <Form.Item
            name="leadAuditor"
            label="主审人"
          >
            <Input placeholder="请输入主审人姓名" />
          </Form.Item>
          <Form.Item
            name="teamMembers"
            label="团队成员"
          >
            <TextArea rows={3} placeholder="请输入团队成员，多个成员用逗号分隔" />
          </Form.Item>
        </Form>
      </Modal>

      <NoticeEditorModal
        open={noticeModalOpen}
        project={noticeProject}
        onCancel={() => setNoticeModalOpen(false)}
      />

      <ImplementationPlanModal
        open={planModalOpen}
        project={planProject}
        onCancel={() => setPlanModalOpen(false)}
      />

      {/* 项目资料上传弹窗 */}
      <Modal
        title={
          <Space>
            <UploadOutlined style={{ color: '#1890ff' }} />
            上传项目资料 — {uploadProject?.name}
            {uploadProjectType && (
              <Tag color="blue">
                {AUDIT_TYPE_OPTIONS.find((t) => t.key === uploadProjectType)?.name || uploadProjectType}
              </Tag>
            )}
          </Space>
        }
        open={uploadModalOpen}
        onCancel={() => setUploadModalOpen(false)}
        footer={[
          <Button
            key="organize"
            icon={<PartitionOutlined />}
            loading={organizing}
            onClick={handleOrganizeDocs}
          >
            自动归类并规范命名
          </Button>,
          <Button key="close" onClick={() => setUploadModalOpen(false)}>
            关闭
          </Button>,
        ]}
        width={700}
        destroyOnHidden
      >
        <div style={{ marginBottom: 16 }}>
          <Alert
            message="支持多文件/文件夹上传"
            description="支持 Word、Excel、PPT、PDF、TXT、图片、压缩包(ZIP自动解压)等主流格式，单个文件不超过100MB。上传的资料将用于AI生成实施方案和取证单。"
            type="info"
            showIcon
          />
        </div>

        <Dragger
          multiple
          directory={false}
          customRequest={handleUpload}
          beforeUpload={beforeUpload}
          showUploadList={false}
          accept={allowedExtensions.join(',')}
          style={{ marginBottom: 16 }}
        >
          <p className="ant-upload-drag-icon">
            <InboxOutlined style={{ color: '#1890ff', fontSize: 48 }} />
          </p>
          <p className="ant-upload-text">点击或拖拽文件到此区域上传</p>
          <p className="ant-upload-hint">
            支持批量上传多个文件，也支持上传ZIP压缩包（自动解压）
          </p>
        </Dragger>

        {uploadedFiles.length > 0 && (
          <div style={{ marginBottom: 16 }}>
            <div style={{ fontWeight: 500, marginBottom: 8 }}>本次上传进度：</div>
            <List
              size="small"
              dataSource={uploadedFiles}
              renderItem={(f) => (
                <List.Item>
                  <List.Item.Meta
                    title={f.name}
                    description={
                      f.status === 'error'
                        ? <span style={{ color: '#ff4d4f' }}>{f.error || '上传失败'}</span>
                        : f.status === 'done'
                          ? <span style={{ color: '#52c41a' }}>上传成功</span>
                          : <Progress percent={f.percent || 0} size="small" />
                    }
                  />
                </List.Item>
              )}
            />
          </div>
        )}

        <div>
          <div style={{ fontWeight: 500, marginBottom: 8 }}>
            <FileDoneOutlined /> 已上传资料（{projectDocs.length}个）
          </div>
          {docsLoading ? (
            <div style={{ textAlign: 'center', padding: 16, color: '#999' }}>加载中...</div>
          ) : projectDocs.length === 0 ? (
            <div style={{ textAlign: 'center', padding: 16, color: '#999', background: '#fafafa', borderRadius: 4 }}>
              暂无上传资料，请先上传文档
            </div>
          ) : (
            <List
              size="small"
              dataSource={projectDocs}
              style={{ maxHeight: 200, overflow: 'auto', border: '1px solid #f0f0f0', borderRadius: 4 }}
              renderItem={(doc: any) => (
                <List.Item>
                  <List.Item.Meta
                    avatar={<FileTextOutlined style={{ color: '#1890ff' }} />}
                    title={doc.original_name || doc.filename || doc.name || '未命名'}
                    description={
                      <Space size={8}>
                        <Tag color="blue">{(doc.file_type || doc.suffix || '').toUpperCase().replace('.', '')}</Tag>
                        {doc.size && <span style={{ color: '#999', fontSize: 12 }}>{Math.round(doc.size / 1024)} KB</span>}
                        <span style={{ color: '#999', fontSize: 12 }}>{formatDate(doc.uploaded_at)}</span>
                      </Space>
                    }
                  />
                </List.Item>
              )}
            />
          )}
        </div>
      </Modal>
    </div>
  )
}
