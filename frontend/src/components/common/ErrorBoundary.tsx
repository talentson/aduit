import { Component, type ErrorInfo, type PropsWithChildren } from 'react'
import { Result, Button, Space, Typography, Collapse } from 'antd'

const { Text, Paragraph } = Typography

interface Props extends PropsWithChildren {
  /** Optional display name for the wrapped component */
  componentName?: string
  /** Optional custom retry callback, returns Promise that resolves on success */
  onRetry?: () => Promise<void>
  /** Optional callback invoked when error is caught */
  onError?: (error: Error, errorInfo: ErrorInfo) => void
}

interface State {
  hasError: boolean
  error?: Error
  errorInfo?: ErrorInfo
  retrying: boolean
  retryCount: number
}

const MAX_RETRY_COUNT = 3

/**
 * Global async error handler — catches unhandled promise rejections and window errors
 * that React ErrorBoundary cannot catch (e.g. event handlers, setTimeout, etc.)
 */
function registerGlobalErrorHandler() {
  if (typeof window === 'undefined') return

  // Already registered
  if ((window as any).__errorBoundaryHandlerRegistered) return
  ;(window as any).__errorBoundaryHandlerRegistered = true

  window.addEventListener('error', (event: ErrorEvent) => {
    const msg = event.message || '未知脚本错误'
    const stack = event.error?.stack || ''
    const origin = event.filename ? ` (来源: ${event.filename}:${event.lineno})` : ''
    console.error(`[全局脚本错误]${origin}`, msg, stack)
  })

  window.addEventListener('unhandledrejection', (event: PromiseRejectionEvent) => {
    const reason = event.reason
    const message = reason instanceof Error ? reason.message : String(reason)
    const stack = reason instanceof Error ? reason.stack : ''
    console.error('[未捕获的 Promise 拒绝]', message, stack)
  })
}

registerGlobalErrorHandler()

/** Format error details for display */
function formatErrorStack(error?: Error, info?: ErrorInfo): string {
  const parts: string[] = []
  if (error?.stack) {
    parts.push(error.stack)
  } else if (error) {
    parts.push(`${error.name}: ${error.message}`)
  }
  if (info?.componentStack) {
    parts.push('\n--- React 组件树 ---\n', info.componentStack)
  }
  return parts.join('\n')
}

/** Categorize error message for user-friendly display */
function getUserFriendlyMessage(error?: Error): { title: string; subtitle: string } {
  if (!error) {
    return { title: '发生未知错误', subtitle: '很抱歉，系统遇到了一个未预期的问题。' }
  }

  const msg = error.message.toLowerCase()

  if (msg.includes('network') || msg.includes('fetch') || msg.includes('econnrefused')) {
    return {
      title: '网络连接异常',
      subtitle: '无法连接到服务器，请检查您的网络连接后重试。',
    }
  }

  if (msg.includes('timeout')) {
    return {
      title: '请求超时',
      subtitle: '服务器响应时间过长，请稍后重试。',
    }
  }

  if (msg.includes('401') || msg.includes('unauthorized')) {
    return {
      title: '登录已过期',
      subtitle: '您的登录状态已失效，请重新登录后继续操作。',
    }
  }

  if (msg.includes('403') || msg.includes('forbidden')) {
    return {
      title: '权限不足',
      subtitle: '您没有执行此操作的权限，请联系管理员。',
    }
  }

  if (msg.includes('404') || msg.includes('not found')) {
    return {
      title: '页面未找到',
      subtitle: '您访问的页面不存在或已被移除。',
    }
  }

  if (msg.includes('500') || msg.includes('internal')) {
    return {
      title: '服务器内部错误',
      subtitle: '服务器遇到了问题，请稍后再试或联系技术支持。',
    }
  }

  return {
    title: '页面出错了',
    subtitle: error.message || '很抱歉，系统遇到了一个未预期的问题。',
  }
}

export default class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, retrying: false, retryCount: 0 }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error, retrying: false, retryCount: 0 }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // 1. 完整错误日志上报到 console（含堆栈追踪）
    const stack = formatErrorStack(error, info)
    const componentName = this.props.componentName || '未命名组件'
    console.error(
      `[ErrorBoundary] 组件 "${componentName}" 发生错误:`,
      '\n--- 错误信息 ---\n',
      `${error.name}: ${error.message}`,
      '\n--- 完整堆栈 ---\n',
      stack
    )

    // 保存 errorInfo 供 UI 展示
    this.setState({ errorInfo: info })

    // 用户自定义回调
    this.props.onError?.(error, info)
  }

  /** Reset the error boundary to initial state */
  handleReset = () => {
    this.setState({ hasError: false, error: undefined, errorInfo: undefined, retrying: false, retryCount: 0 })
  }

  /** Retry: run custom callback or simply re-render children */
  handleRetry = async () => {
    if (this.state.retrying) return

    this.setState({ retrying: true })

    try {
      if (this.props.onRetry) {
        await this.props.onRetry()
        // Retry callback succeeded — reset error state
        this.setState({ hasError: false, error: undefined, errorInfo: undefined, retrying: false, retryCount: 0 })
        return
      }

      // Default: just reset and let React re-render children
      if (this.state.retryCount < MAX_RETRY_COUNT) {
        this.setState({
          hasError: false,
          error: undefined,
          errorInfo: undefined,
          retrying: false,
          retryCount: this.state.retryCount + 1,
        })
      } else {
        // Exceeded max retries, stay in error state
        this.setState({ retrying: false })
      }
    } catch (retryError) {
      console.error('[ErrorBoundary] 重试失败:', retryError)
      this.setState({
        error: retryError instanceof Error ? retryError : new Error(String(retryError)),
        retrying: false,
      })
    }
  }

  render() {
    if (this.state.hasError) {
      const { title, subtitle } = getUserFriendlyMessage(this.state.error)
      const componentName = this.props.componentName
      const stackTrace = formatErrorStack(this.state.error, this.state.errorInfo)
      const showRetry = this.state.retryCount < MAX_RETRY_COUNT

      return (
        <Result
          status="error"
          title={
            <Space direction="vertical" size={0}>
              <span>{title}</span>
              {componentName && (
                <Text type="secondary" style={{ fontSize: 12 }}>
                  组件: {componentName}
                </Text>
              )}
            </Space>
          }
          subTitle={subtitle}
          extra={
            <Space>
              <Button
                type="primary"
                onClick={this.handleRetry}
                loading={this.state.retrying}
                disabled={!showRetry}
              >
                {this.state.retrying ? '重试中...' : showRetry ? '重试' : '已达重试上限'}
              </Button>
              <Button onClick={this.handleReset}>重置</Button>
              {this.state.error && (
                <Button danger onClick={() => window.location.reload()}>
                  刷新页面
                </Button>
              )}
            </Space>
          }
          style={{ padding: '40px 24px' }}
        >
          {/* Collapsible error details — visible in development or when user expands */}
          {this.state.error && (
            <Collapse
              items={[
                {
                  key: 'details',
                  label: '查看技术详情',
                  children: (
                    <div>
                      <Paragraph code copyable={{ text: stackTrace }}>
                        {stackTrace}
                      </Paragraph>
                    </div>
                  ),
                },
              ]}
              size="small"
              style={{ marginTop: 16, textAlign: 'left', maxWidth: 600, margin: '16px auto 0' }}
            />
          )}
        </Result>
      )
    }

    return this.props.children
  }
}
