import React from 'react'
import ReactDOM from 'react-dom/client'
import { ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import App from './App'
import ErrorBoundary from './components/ErrorBoundary'
import './index.css'

// v5.0.0: 添加全局错误处理
// 捕获未处理的Promise rejection
window.addEventListener('unhandledrejection', (event) => {
  console.error('未处理的Promise rejection:', event.reason)
  // 可以在这里添加错误上报逻辑
})

// 捕获全局错误
window.addEventListener('error', (event) => {
  console.error('全局错误:', event.error)
  // 可以在这里添加错误上报逻辑
})

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <ConfigProvider locale={zhCN}>
        <App />
      </ConfigProvider>
    </ErrorBoundary>
  </React.StrictMode>,
)
