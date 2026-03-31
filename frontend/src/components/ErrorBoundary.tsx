import React, { Component, ErrorInfo, ReactNode } from 'react'
import { Result, Button } from 'antd'

interface Props {
  children: ReactNode
}

interface State {
  hasError: boolean
  error: Error | null
  errorInfo: ErrorInfo | null
}

/**
 * 错误边界组件
 * 
 * v5.0.0 新增组件
 * 
 * 功能:
 * 1. 捕获子组件的JavaScript错误
 * 2. 防止整个应用崩溃(白屏)
 * 3. 显示友好的错误提示
 * 4. 提供恢复选项(刷新页面、返回首页)
 * 5. 开发环境显示错误详情
 */
class ErrorBoundary extends Component<Props, State> {
  constructor(props: Props) {
    super(props)
    this.state = {
      hasError: false,
      error: null,
      errorInfo: null,
    }
  }

  static getDerivedStateFromError(error: Error): Partial<State> {
    // 更新state,下一次渲染显示降级UI
    return { hasError: true, error }
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    // 记录错误日志
    console.error('ErrorBoundary捕获错误:', error, errorInfo)
    
    this.setState({
      error,
      errorInfo,
    })
    
    // 可选: 发送错误到监控服务
    // sendErrorToMonitoring(error, errorInfo)
  }

  handleRefresh = () => {
    window.location.reload()
  }

  handleGoHome = () => {
    window.location.href = '/'
  }

  render() {
    if (this.state.hasError) {
      return (
        <div style={{ 
          padding: '50px', 
          textAlign: 'center',
          minHeight: '100vh',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          background: '#f0f2f5'
        }}>
          <Result
            status="error"
            title="页面加载失败"
            subTitle={this.state.error?.message || '抱歉,页面遇到了一些问题'}
            extra={[
              <Button type="primary" key="refresh" onClick={this.handleRefresh}>
                刷新页面
              </Button>,
              <Button key="home" onClick={this.handleGoHome}>
                返回首页
              </Button>,
            ]}
          />
          {import.meta.env.DEV && (
            <details style={{ 
              textAlign: 'left', 
              marginTop: '20px',
              padding: '20px',
              background: '#fff',
              borderRadius: '8px',
              maxWidth: '800px',
              width: '100%'
            }}>
              <summary style={{ cursor: 'pointer', marginBottom: '10px', fontWeight: 'bold' }}>
                错误详情(仅开发环境显示)
              </summary>
              <div style={{ color: '#ff4d4f' }}>
                <p><strong>错误信息:</strong></p>
                <pre style={{ 
                  background: '#fff1f0', 
                  padding: '10px', 
                  borderRadius: '4px',
                  overflow: 'auto'
                }}>
                  {this.state.error?.stack}
                </pre>
                {this.state.errorInfo && (
                  <>
                    <p style={{ marginTop: '10px' }}><strong>组件堆栈:</strong></p>
                    <pre style={{ 
                      background: '#fff1f0', 
                      padding: '10px', 
                      borderRadius: '4px',
                      overflow: 'auto'
                    }}>
                      {this.state.errorInfo.componentStack}
                    </pre>
                  </>
                )}
              </div>
            </details>
          )}
        </div>
      )
    }

    return this.props.children
  }
}

export default ErrorBoundary
