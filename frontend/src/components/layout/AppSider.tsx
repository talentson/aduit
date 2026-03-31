import { Layout, Menu } from 'antd'
import { useNavigate, useLocation } from 'react-router-dom'
import {
  DashboardOutlined,
  BookOutlined,
  FileTextOutlined,
  AuditOutlined,
  BankOutlined,
  SettingOutlined,
  CloudServerOutlined,
  RobotOutlined,
  ExperimentOutlined,
  DatabaseOutlined,
  ApartmentOutlined,
} from '@ant-design/icons'

const { Sider } = Layout

const menuItems = [
  {
    key: '/dashboard',
    icon: <DashboardOutlined />,
    label: '工作台',
  },
  {
    key: '/knowledge-center',
    icon: <ApartmentOutlined />,
    label: '智能知识中心',
  },
  {
    key: '/knowledge',
    icon: <BookOutlined />,
    label: '知识库',
  },
  {
    key: '/audit',
    icon: <AuditOutlined />,
    label: '审计分析',
  },
  {
    key: '/forensics',
    icon: <ExperimentOutlined />,
    label: '审计取证',
  },
  {
    key: '/working-paper',
    icon: <FileTextOutlined />,
    label: '工作底稿',
  },
  {
    key: '/documents',
    icon: <FileTextOutlined />,
    label: '审计文书',
  },
  {
    key: '/bank-flow',
    icon: <BankOutlined />,
    label: '银行流水',
  },
  {
    key: '/data-collection',
    icon: <DatabaseOutlined />,
    label: '数据采集',
  },
  {
    key: '/ai-assistant',
    icon: <RobotOutlined />,
    label: 'AI助手',
  },
  {
    key: '/settings',
    icon: <SettingOutlined />,
    label: '系统设置',
  },
]

function AppSider() {
  const navigate = useNavigate()
  const location = useLocation()

  const handleMenuClick = ({ key }: { key: string }) => {
    navigate(key)
  }

  return (
    <Sider
      width={220}
      className="app-sider"
      breakpoint="lg"
      collapsedWidth="0"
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
        <CloudServerOutlined style={{ fontSize: 28, color: '#fff', marginRight: 8 }} />
        <span style={{ fontSize: 18, fontWeight: 600, color: '#fff' }}>审计系统</span>
      </div>
      
      <Menu
        theme="dark"
        mode="inline"
        selectedKeys={[location.pathname]}
        items={menuItems}
        onClick={handleMenuClick}
        style={{
          background: 'transparent',
          borderRight: 0,
          marginTop: 16,
        }}
      />
    </Sider>
  )
}

export default AppSider
