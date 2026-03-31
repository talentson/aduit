import React from 'react'
import { Empty, Button } from 'antd'
import { FileTextOutlined, FolderOutlined, SearchOutlined } from '@ant-design/icons'

interface EmptyStateProps {
  type?: 'default' | 'document' | 'folder' | 'search'
  title?: string
  description?: string
  action?: {
    text: string
    onClick: () => void
  }
}

/**
 * 空状态组件
 * 
 * v5.0.0 新增组件
 * 
 * 功能:
 * 1. 统一的空状态展示
 * 2. 支持多种类型(默认、文档、文件夹、搜索)
 * 3. 支持自定义标题和描述
 * 4. 支持操作按钮
 */
const EmptyState: React.FC<EmptyStateProps> = ({
  type = 'default',
  title,
  description,
  action
}) => {
  const getIcon = () => {
    switch (type) {
      case 'document':
        return <FileTextOutlined style={{ fontSize: 48, color: '#bfbfbf' }} />
      case 'folder':
        return <FolderOutlined style={{ fontSize: 48, color: '#bfbfbf' }} />
      case 'search':
        return <SearchOutlined style={{ fontSize: 48, color: '#bfbfbf' }} />
      default:
        return undefined
    }
  }

  const getDefaultTitle = () => {
    switch (type) {
      case 'document':
        return '暂无文档'
      case 'folder':
        return '暂无文件夹'
      case 'search':
        return '未找到相关内容'
      default:
        return '暂无数据'
    }
  }

  const getDefaultDescription = () => {
    switch (type) {
      case 'document':
        return '还没有上传任何文档'
      case 'folder':
        return '还没有创建任何文件夹'
      case 'search':
        return '请尝试其他搜索条件'
      default:
        return ''
    }
  }

  return (
    <div style={{
      padding: '40px 0',
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center'
    }}>
      {getIcon() && (
        <div style={{ marginBottom: 16 }}>
          {getIcon()}
        </div>
      )}
      <Empty
        image={Empty.PRESENTED_IMAGE_SIMPLE}
        description={
          <span>
            {title || getDefaultTitle()}
            {description && <div style={{ color: '#8c8c8c', marginTop: 8 }}>{description}</div>}
            {!description && getDefaultDescription() && (
              <div style={{ color: '#8c8c8c', marginTop: 8 }}>{getDefaultDescription()}</div>
            )}
          </span>
        }
      >
        {action && (
          <Button type="primary" onClick={action.onClick}>
            {action.text}
          </Button>
        )}
      </Empty>
    </div>
  )
}

export default EmptyState
