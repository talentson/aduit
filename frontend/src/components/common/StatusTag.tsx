import { Tag } from 'antd'

const colorMap: Record<string, string> = {
  draft: 'default', confirmed: 'green', rejected: 'red',
  pending: 'default', syncing: 'processing', completed: 'success', failed: 'error',
  active: 'green', inactive: 'default',
}

const labelMap: Record<string, string> = {
  draft: '草稿', confirmed: '已确认', rejected: '已拒绝',
  pending: '待同步', syncing: '同步中', completed: '已完成', failed: '失败',
  active: '启用', inactive: '停用',
}

export default function StatusTag({ status }: { status: string }) {
  return <Tag color={colorMap[status] || 'default'}>{labelMap[status] || status}</Tag>
}