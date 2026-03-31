import React from 'react'
import { Alert, Button, Space, Typography } from 'antd'
import { ReloadOutlined, CloseCircleOutlined } from '@ant-design/icons'

const { Text } = Typography

interface ErrorAlertProps {
  message: string
  description?: string
  errorCode?: string | null
  onRetry?: () => void
  onDismiss?: () => void
  showRetry?: boolean
  type?: 'error' | 'warning' | 'info'
}

const ErrorAlert: React.FC<ErrorAlertProps> = ({
  message,
  description,
  errorCode,
  onRetry,
  onDismiss,
  showRetry = true,
  type = 'error',
}) => {
  const getSolution = (code: string | null | undefined): string | null => {
    if (!code) return null

    const solutions: Record<string, string> = {
      '401': '请重新登录',
      '403': '请联系管理员获取权限',
      '404': '请检查资源是否存在',
      '500': '请稍后重试或联系技术支持',
      'NETWORK': '请检查网络连接',
      'TIMEOUT': '请检查网络连接或稍后重试',
    }

    return solutions[code] || '请稍后重试或联系技术支持'
  }

  const solution = getSolution(errorCode)

  return (
    <Alert
      message={
        <Space>
          <CloseCircleOutlined />
          <Text strong>{message}</Text>
          {errorCode && (
            <Text type="secondary" style={{ fontSize: 12 }}>
              (错误代码: {errorCode})
            </Text>
          )}
        </Space>
      }
      description={
        <div>
          {description && <p style={{ marginBottom: 8 }}>{description}</p>}
          {solution && (
            <p style={{ marginBottom: 8, color: '#666' }}>
              <Text type="secondary">建议解决方案: {solution}</Text>
            </p>
          )}
          {(showRetry && onRetry) && (
            <Button
              type="primary"
              size="small"
              icon={<ReloadOutlined />}
              onClick={onRetry}
              style={{ marginTop: 8 }}
            >
              重试
            </Button>
          )}
        </div>
      }
      type={type}
      closable={!!onDismiss}
      onClose={onDismiss}
      showIcon={false}
      style={{ marginBottom: 16 }}
    />
  )
}

export default ErrorAlert
