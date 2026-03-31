import React from 'react'
import { Spin, Progress, Typography } from 'antd'
import { LoadingOutlined } from '@ant-design/icons'

const { Text } = Typography

interface EnhancedLoadingProps {
  tip?: string
  progress?: number
  showProgress?: boolean
  delay?: number
  fullscreen?: boolean
  size?: 'small' | 'default' | 'large'
}

const EnhancedLoading: React.FC<EnhancedLoadingProps> = ({
  tip = '加载中...',
  progress = 0,
  showProgress = false,
  delay = 200,
  fullscreen = false,
  size = 'large',
}) => {
  const content = (
    <div style={{ textAlign: 'center' }}>
      <Spin
        size={size}
        tip={showProgress && progress > 0 ? `${tip} (${progress}%)` : tip}
        delay={delay}
        indicator={<LoadingOutlined style={{ fontSize: size === 'large' ? 48 : 24 }} spin />}
      />
      {showProgress && progress > 0 && (
        <div style={{ marginTop: 16, width: 200 }}>
          <Progress
            percent={progress}
            size="small"
            status="active"
            showInfo={false}
          />
          <Text type="secondary" style={{ fontSize: 12 }}>
            {progress}% 完成
          </Text>
        </div>
      )}
    </div>
  )

  if (fullscreen) {
    return (
      <div
        style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          background: 'rgba(255, 255, 255, 0.9)',
          zIndex: 9999,
        }}
      >
        {content}
      </div>
    )
  }

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: 48,
      }}
    >
      {content}
    </div>
  )
}

export default EnhancedLoading
