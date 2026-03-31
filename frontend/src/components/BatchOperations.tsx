import { useState } from 'react'
import {
  Button,
  Space,
  Popconfirm,
  message,
  Select,
  Tooltip,
} from 'antd'
import {
  DeleteOutlined,
  EditOutlined,
  ExclamationCircleOutlined,
  CheckOutlined,
  MoreOutlined,
} from '@ant-design/icons'

interface BatchOperationsProps {
  selectedKeys: string[]
  onBatchDelete: (keys: string[]) => void
  onBatchUpdate: (keys: string[], status: string) => void
  disabled?: boolean
}

const BatchOperations: React.FC<BatchOperationsProps> = ({
  selectedKeys,
  onBatchDelete,
  onBatchUpdate,
  disabled = false,
}) => {
  const [status, setStatus] = useState('')

  const handleBatchDelete = () => {
    if (selectedKeys.length === 0) {
      message.warning('请选择要删除的项目')
      return
    }
    onBatchDelete(selectedKeys)
  }

  const handleBatchUpdate = () => {
    if (selectedKeys.length === 0) {
      message.warning('请选择要更新的项目')
      return
    }
    if (!status) {
      message.warning('请选择状态')
      return
    }
    onBatchUpdate(selectedKeys, status)
  }

  if (selectedKeys.length === 0) {
    return null
  }

  return (
    <Space style={{ marginBottom: 16 }}>
      <span>已选择 {selectedKeys.length} 项</span>
      <Button
        type="primary"
        icon={<CheckOutlined />}
        onClick={handleBatchUpdate}
        disabled={disabled}
      >
        批量更新
      </Button>
      <Select
        value={status}
        onChange={setStatus}
        style={{ width: 120 }}
        placeholder="选择状态"
        options={[
          { value: 'pending', label: '待处理' },
          { value: 'confirmed', label: '已确认' },
          { value: 'resolved', label: '已解决' },
        ]}
      />
      <Popconfirm
        title="确定要删除这些项目吗？"
        icon={<ExclamationCircleOutlined />}
        onConfirm={handleBatchDelete}
        okText="确定"
        cancelText="取消"
      >
        <Button
          danger
          icon={<DeleteOutlined />}
          disabled={disabled}
        >
          批量删除
        </Button>
      </Popconfirm>
    </Space>
  )
}

export default BatchOperations
