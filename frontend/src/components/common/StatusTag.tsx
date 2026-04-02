import { Tag, type TagProps } from 'antd'

const statusMap: Record<string, { color: string; text: string }> = {
  draft: { color: 'default', text: '草稿' },
  active: { color: 'processing', text: '进行中' },
  completed: { color: 'success', text: '已完成' },
  archived: { color: 'default', text: '已归档' },
  pending: { color: 'warning', text: '待处理' },
  processing: { color: 'processing', text: '处理中' },
  confirmed: { color: 'success', text: '已确认' },
  resolved: { color: 'success', text: '已解决' },
  failed: { color: 'error', text: '失败' },
  cancelled: { color: 'default', text: '已取消' },
  synced: { color: 'success', text: '已同步' },
  syncing: { color: 'processing', text: '同步中' },

  low: { color: 'default', text: '低' },
  medium: { color: 'warning', text: '中' },
  high: { color: 'orange', text: '高' },
  critical: { color: 'error', text: '严重' },

  generated: { color: 'success', text: '已生成' },
  approved: { color: 'success', text: '已审批' },
}

export interface StatusTagProps {
  status: string
  label?: string
}

export default function StatusTag({ status, label }: StatusTagProps) {
  const config = statusMap[status.toLowerCase()] || { color: 'default', text: status }
  return (
    <Tag color={config.color as TagProps['color']}>
      {label || config.text}
    </Tag>
  )
}
