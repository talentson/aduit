/**
 * 全局加载状态组件
 * 提供统一的加载提示体验
 */

import React from 'react';
import { Spin, Progress } from 'antd';
import { LoadingOutlined } from '@ant-design/icons';

interface LoadingOverlayProps {
  visible: boolean;
  tip?: string;
  progress?: number;
  showProgress?: boolean;
}

export const LoadingOverlay: React.FC<LoadingOverlayProps> = ({
  visible,
  tip = '加载中...',
  progress,
  showProgress = false,
}) => {
  if (!visible) return null;

  return (
    <div
      style={{
        position: 'fixed',
        top: 0,
        left: 0,
        right: 0,
        bottom: 0,
        backgroundColor: 'rgba(255, 255, 255, 0.8)',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'center',
        alignItems: 'center',
        zIndex: 9999,
      }}
    >
      <Spin
        indicator={<LoadingOutlined style={{ fontSize: 48 }} spin />}
        tip={tip}
        size="large"
      />
      {showProgress && progress !== undefined && (
        <div style={{ marginTop: 20, width: 300 }}>
          <Progress percent={progress} status="active" />
        </div>
      )}
    </div>
  );
};

/**
 * AI处理加载组件
 */
export const AILoading: React.FC<{ message?: string }> = ({ message = 'AI正在处理...' }) => {
  return (
    <div
      style={{
        padding: '20px',
        textAlign: 'center',
      }}
    >
      <Spin
        indicator={<LoadingOutlined style={{ fontSize: 32 }} spin />}
        tip={message}
      />
      <div style={{ marginTop: 10, color: '#999', fontSize: 12 }}>
        这可能需要几秒到几十秒，请耐心等待
      </div>
    </div>
  );
};

/**
 * 文档处理加载组件
 */
export const DocumentLoading: React.FC<{ filename?: string }> = ({ filename }) => {
  return (
    <div
      style={{
        padding: '20px',
        textAlign: 'center',
      }}
    >
      <Spin
        indicator={<LoadingOutlined style={{ fontSize: 32 }} spin />}
        tip={`正在处理文档${filename ? `: ${filename}` : '...'}`}
      />
      <div style={{ marginTop: 10, color: '#999', fontSize: 12 }}>
        文档解析中，包括OCR识别和内容提取
      </div>
    </div>
  );
};
