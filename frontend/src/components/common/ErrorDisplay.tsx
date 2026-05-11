import React from 'react';
import { Result, Button, Alert, Typography } from 'antd';
import { ReloadOutlined, HomeOutlined } from '@ant-design/icons';
import { AuditError } from '../../utils/errorHandler';

const { Paragraph, Text } = Typography;

interface ErrorDisplayProps {
  error?: AuditError | Error | string | null;
  onRetry?: () => void;
  onHome?: () => void;
  showDetails?: boolean;
}

export const PageError: React.FC<ErrorDisplayProps> = ({
  error,
  onRetry,
  onHome,
  showDetails = false,
}) => {
  let errorMessage = '发生未知错误';
  let errorDetails: string | undefined;

  if (error instanceof AuditError) {
    errorMessage = error.message;
    errorDetails = error.details ? JSON.stringify(error.details) : undefined;
  } else if (error instanceof Error) {
    errorMessage = error.message;
    errorDetails = error.stack;
  } else if (typeof error === 'string') {
    errorMessage = error;
  }

  return (
    <Result
      status="error"
      title="出错了"
      subTitle={errorMessage}
      extra={[
        onRetry && (
          <Button key="retry" type="primary" icon={<ReloadOutlined />} onClick={onRetry}>
            重试
          </Button>
        ),
        onHome && (
          <Button key="home" icon={<HomeOutlined />} onClick={onHome}>
            返回首页
          </Button>
        ),
      ].filter(Boolean)}
    >
      {showDetails && errorDetails && (
        <div style={{ textAlign: 'left', maxWidth: 600, margin: '0 auto' }}>
          <Paragraph>
            <Text strong>错误详情：</Text>
          </Paragraph>
          <Paragraph>
            <Text code>{errorDetails}</Text>
          </Paragraph>
        </div>
      )}
    </Result>
  );
};

export const ComponentError: React.FC<ErrorDisplayProps> = ({
  error,
  onRetry,
}) => {
  let errorMessage = '发生错误';

  if (error instanceof AuditError) {
    errorMessage = error.message;
  } else if (error instanceof Error) {
    errorMessage = error.message;
  } else if (typeof error === 'string') {
    errorMessage = error;
  }

  return (
    <Alert
      message="操作失败"
      description={errorMessage}
      type="error"
      showIcon
      action={
        onRetry && (
          <Button size="small" danger onClick={onRetry}>
            重试
          </Button>
        )
      }
    />
  );
};

export const NetworkError: React.FC<{ onRetry?: () => void }> = ({ onRetry }) => {
  return (
    <Result
      status="warning"
      title="网络连接失败"
      subTitle="请检查您的网络连接，然后重试"
      extra={
        onRetry && (
          <Button type="primary" icon={<ReloadOutlined />} onClick={onRetry}>
            重新连接
          </Button>
        )
      }
    />
  );
};

export const PermissionError: React.FC<{ requiredPermission?: string }> = ({
  requiredPermission,
}) => {
  return (
    <Result
      status="403"
      title="无权限访问"
      subTitle={
        requiredPermission
          ? `需要权限: ${requiredPermission}`
          : '您没有权限访问此页面或执行此操作'
      }
      extra={
        <Button type="primary" href="/">
          返回首页
        </Button>
      }
    />
  );
};
