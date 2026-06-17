import { Empty, Button } from 'antd'

interface EmptyStateProps {
  description?: string
  onAction?: () => void
  actionText?: string
}

export default function EmptyState({ description = '暂无数据', onAction, actionText }: EmptyStateProps) {
  return (
    <Empty description={description} image={Empty.PRESENTED_IMAGE_SIMPLE}>
      {onAction && actionText && <Button type="primary" onClick={onAction}>{actionText}</Button>}
    </Empty>
  )
}