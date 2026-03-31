import React from 'react';
import { Layout, Menu, Typography } from 'antd';
import {
  DashboardOutlined,
  AuditOutlined,
  BookOutlined,
  RobotOutlined,
  SettingOutlined,
  CloudServerOutlined,
} from '@ant-design/icons';

const { Sider } = Layout;
const { Text } = Typography;

interface UnifiedSidebarProps {
  activeModule: string;
  onModuleChange: (module: string) => void;
}

const menuItems = [
  {
    key: 'dashboard',
    icon: <DashboardOutlined />,
    label: '工作台',
  },
  {
    key: 'audit',
    icon: <AuditOutlined />,
    label: '审计项目',
  },
  {
    key: 'knowledge',
    icon: <BookOutlined />,
    label: '知识中心',
  },
  {
    key: 'ai-assistant',
    icon: <RobotOutlined />,
    label: 'AI助手',
  },
  {
    key: 'settings',
    icon: <SettingOutlined />,
    label: '系统设置',
  },
];

const UnifiedSidebar: React.FC<UnifiedSidebarProps> = ({ activeModule, onModuleChange }) => {
  return (
    <Sider
      width={200}
      theme="dark"
      style={{
        height: '100vh',
        position: 'fixed',
        left: 0,
        top: 0,
        bottom: 0,
        zIndex: 100,
      }}
    >
      <div
        style={{
          height: 64,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          borderBottom: '1px solid rgba(255,255,255,0.1)',
        }}
      >
        <CloudServerOutlined style={{ fontSize: 24, color: '#fff', marginRight: 8 }} />
        <Text style={{ fontSize: 16, fontWeight: 600, color: '#fff' }}>
          审计工作平台
        </Text>
      </div>
      
      <Menu
        theme="dark"
        mode="inline"
        selectedKeys={[activeModule]}
        items={menuItems}
        onClick={({ key }) => onModuleChange(key)}
        style={{
          background: 'transparent',
          borderRight: 0,
          marginTop: 16,
        }}
      />
    </Sider>
  );
};

export default UnifiedSidebar;
