import React from 'react'
import { Spin } from 'antd'

interface GlobalLoadingProps {
  tip?: string
  delay?: number
}

/**
 * 全局Loading组件
 * 
 * v5.0.0 新增组件
 * 
 * 功能:
 * 1. 全屏Loading遮罩
 * 2. 支持自定义提示文字
 * 3. 支持延迟显示(避免闪烁)
 */
const GlobalLoading: React.FC<GlobalLoadingProps> = ({ 
  tip = '加载中...', 
  delay = 200 
}) => {
  return (
    <div style={{
      position: 'fixed',
      top: 0,
      left: 0,
      right: 0,
      bottom: 0,
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      background: 'rgba(255, 255, 255, 0.8)',
      zIndex: 9999
    }}>
      <Spin size="large" tip={tip} delay={delay} />
    </div>
  )
}

export default GlobalLoading
