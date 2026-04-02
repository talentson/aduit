import { Menu } from 'antd'
import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { SIDEBAR_MENU, type MenuItem } from '../../lib/routes'
import {
  DashboardOutlined,
  AuditOutlined,
  BookOutlined,
  FileTextOutlined,
  SyncOutlined,
  BankOutlined,
  RobotOutlined,
  SettingOutlined,
  SafetyCertificateOutlined,
} from '@ant-design/icons'

const iconMap: Record<string, React.ReactNode> = {
  workspace: <DashboardOutlined />,
  audit: <AuditOutlined />,
  'bid-review': <SafetyCertificateOutlined />,
  knowledge: <BookOutlined />,
  documents: <FileTextOutlined />,
  'data-sync': <SyncOutlined />,
  'bank-flow': <BankOutlined />,
  'ai-assistant': <RobotOutlined />,
  settings: <SettingOutlined />,
}

function mapMenuItems(items: MenuItem[]) {
  return items.map((item) => {
    if (item.children) {
      return {
        key: item.key,
        label: item.label,
        icon: iconMap[item.key],
        children: item.children.map((child) => ({
          key: child.key,
          label: child.label,
          icon: iconMap[child.key],
        })),
      }
    }
    return {
      key: item.key,
      label: item.label,
      icon: iconMap[item.key],
    }
  })
}

const pathToKey: Record<string, string> = {}
SIDEBAR_MENU.forEach((item) => {
  if (item.path) pathToKey[item.path] = item.key
  item.children?.forEach((child) => {
    if (child.path) pathToKey[child.path] = child.key
  })
})

export default function AppSidebar({ collapsed }: { collapsed: boolean }) {
  const location = useLocation()
  const navigate = useNavigate()
  const [openKeys, setOpenKeys] = useState<string[]>(['workspace', 'audit', 'bid-review', 'knowledge'])

  const selectedKey = pathToKey[location.pathname] || 'dashboard'

  const handleMenuClick = ({ key }: { key: string }) => {
    for (const item of SIDEBAR_MENU) {
      if (item.key === key && item.path) {
        navigate(item.path)
        return
      }
      if (item.children) {
        for (const child of item.children) {
          if (child.key === key && child.path) {
            navigate(child.path)
            return
          }
        }
      }
    }
  }

  return (
    <Menu
      theme="dark"
      mode="inline"
      inlineCollapsed={collapsed}
      selectedKeys={[selectedKey]}
      openKeys={collapsed ? [] : openKeys}
      onOpenChange={setOpenKeys}
      onClick={handleMenuClick}
      items={mapMenuItems(SIDEBAR_MENU)}
      style={{ borderRight: 0, height: '100%', overflow: 'auto' }}
    />
  )
}
