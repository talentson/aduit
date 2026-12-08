import { useCallback, useEffect, useState } from 'react'
import { Button, Form, Input, Modal, Space, Table } from 'antd'
import { auditAPI, workbenchCaseAPI } from '../../../api'
import { parseError } from '../../../utils/errorHandler'
import type { AuditProject } from '../../../types'

function loadErrorMessage(err: unknown): string {
  if (err instanceof Error) return parseError(err).message
  if (
    typeof err === 'object' &&
    err &&
    'message' in err &&
    typeof (err as { message: unknown }).message === 'string' &&
    (err as { message: string }).message.trim()
  ) {
    return (err as { message: string }).message.trim()
  }
  return parseError(err).message
}

interface WorkbenchProjectStepProps {
  onOpened: (projectId: string, initialStep?: 'prepare') => void
  onDirtyChange?: (dirty: boolean) => void
}

export default function WorkbenchProjectStep({ onOpened, onDirtyChange }: WorkbenchProjectStepProps) {
  const [items, setItems] = useState<AuditProject[]>([])
  const [loading, setLoading] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [createOpen, setCreateOpen] = useState(false)
  const [creating, setCreating] = useState(false)
  const [enteringDrill, setEnteringDrill] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)
  const [drillError, setDrillError] = useState<string | null>(null)
  const [form] = Form.useForm()

  const loadList = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const response = await auditAPI.list({ page: 1, page_size: 10 })
      setItems(response.items ?? [])
    } catch (err: unknown) {
      setItems([])
      setSelectedId(null)
      setLoadError(loadErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadList()
  }, [loadList])

  const openSelected = () => {
    if (!selectedId) return
    onOpened(selectedId)
  }

  const enterDrill = async () => {
    setEnteringDrill(true)
    setDrillError(null)
    try {
      const binding = await workbenchCaseAPI.enterDrill() as { project_id: string }
      onDirtyChange?.(false)
      onOpened(binding.project_id, 'prepare')
    } catch (err: unknown) {
      setDrillError(loadErrorMessage(err))
    } finally {
      setEnteringDrill(false)
    }
  }

  const closeCreate = () => {
    setCreateOpen(false)
    setCreateError(null)
    form.resetFields()
    onDirtyChange?.(false)
  }

  const submitCreate = async () => {
    try {
      const values = await form.validateFields()
      const name = values.name as string
      const description = values.description as string | undefined
      const auditObject = values.audit_object as string | undefined
      setCreating(true)
      setCreateError(null)
      const created = await auditAPI.create({
        name,
        description: description || '',
        audit_object: auditObject || null,
      })
      setCreateOpen(false)
      form.resetFields()
      onDirtyChange?.(false)
      onOpened(created.id)
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'errorFields' in err) return
      setCreateError(loadErrorMessage(err))
    } finally {
      setCreating(false)
    }
  }

  return (
    <div>
      {loadError ? (
        <div>
          <div>{loadError}</div>
          <Button autoInsertSpace={false} onClick={() => void loadList()}>重试</Button>
        </div>
      ) : (
        <Table<AuditProject>
          rowKey="id"
          loading={loading}
          dataSource={items}
          pagination={false}
          rowSelection={{
            type: 'radio',
            selectedRowKeys: selectedId ? [selectedId] : [],
            onChange: (keys) => setSelectedId(keys[0] ? String(keys[0]) : null),
          }}
          onRow={(record) => ({
            onClick: () => setSelectedId(record.id),
          })}
          columns={[{ title: '项目名称', dataIndex: 'name', key: 'name' }]}
        />
      )}
      {drillError ? (
        <div role="alert" style={{ color: '#b42318', marginTop: 12 }}>
          {drillError}
          <Button type="link" onClick={() => void enterDrill()}>重试进入演练项目</Button>
        </div>
      ) : null}
      <Space style={{ marginTop: 16 }} wrap>
        <Button type="primary" disabled={!selectedId} onClick={openSelected}>
          打开项目
        </Button>
        <Button onClick={() => { setCreateError(null); setCreateOpen(true); onDirtyChange?.(true) }}>
          新建项目
        </Button>
        <Button loading={enteringDrill} onClick={() => void enterDrill()}>
          进入 2026-101 演练项目
        </Button>
      </Space>
      <Modal
        title="新建审计项目"
        open={createOpen}
        onCancel={closeCreate}
        onOk={() => void submitCreate()}
        okText="确定"
        confirmLoading={creating}
        destroyOnHidden
      >
        <Form form={form} layout="vertical" preserve={false}>
          <Form.Item
            name="name"
            label="项目名称"
            rules={[{ required: true, message: '请输入项目名称' }]}
          >
            <Input />
          </Form.Item>
          <Form.Item name="audit_object" label="被审计单位/对象">
            <Input />
          </Form.Item>
          <Form.Item name="description" label="项目描述">
            <Input.TextArea rows={3} />
          </Form.Item>
        </Form>
        {createError ? (
          <div>
            <div>{createError}</div>
            <Button autoInsertSpace={false} onClick={() => void submitCreate()}>重试</Button>
          </div>
        ) : null}
      </Modal>
    </div>
  )
}
