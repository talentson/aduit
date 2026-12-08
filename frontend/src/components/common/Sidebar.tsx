import { Menu } from 'antd'
import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { ROUTES, SIDEBAR_MENU, type MenuItem } from '../../lib/routes'
import { parseWorkbenchStep, workbenchPath } from '../../modules/audit/workbench/workbenchUrl'
import {
  DashboardOutlined,
  AuditOutlined,
  BookOutlined,
  FileTextOutlined,
  RobotOutlined,
  SettingOutlined,
  BankOutlined,
  FileProtectOutlined,
  SearchOutlined,
  ApartmentOutlined,
  LinkOutlined,
  SafetyOutlined,
  ThunderboltOutlined,
  CloudSyncOutlined,
  DatabaseOutlined,
  ToolOutlined,
  FolderOutlined,
  AppstoreOutlined,
  CheckCircleOutlined,
  GlobalOutlined,
  ControlOutlined,
} from '@ant-design/icons'

const iconMap: Record<string, React.ReactNode> = {
  dashboard: <DashboardOutlined />,
  workbench: <AuditOutlined />,
  'audit-work': <AuditOutlined />,
  projects: <AuditOutlined />,
  documents: <FileTextOutlined />,
  evidence: <FileProtectOutlined />,
  'evidence-chain': <LinkOutlined />,
  forensics: <SearchOutlined />,
  'working-paper': <FileTextOutlined />,
  reports: <FileProtectOutlined />,
  'ai-capability': <RobotOutlined />,
  analysis: <RobotOutlined />,
  'web-search': <GlobalOutlined />,
  'knowledge-mgmt': <BookOutlined />,
  'knowledge': <BookOutlined />,
  'regulation-versions': <ApartmentOutlined />,
  'rule-engine': <ControlOutlined />,
  'data-analysis': <BankOutlined />,
  'bank-flow': <BankOutlined />,
  'data-collection': <DatabaseOutlined />,
  'bid-review': <SafetyOutlined />,
  'bid-collusion': <ThunderboltOutlined />,
  'bid-compliance': <CheckCircleOutlined />,
  'bid-full-review': <SearchOutlined />,
  tools: <ToolOutlined />,
  materials: <FolderOutlined />,
  'case-categories': <AppstoreOutlined />,
  rectification: <CheckCircleOutlined />,
  'data-sync': <CloudSyncOutlined />,
  system: <SettingOutlined />,
  settings: <SettingOutlined />,
  'system-settings': <ControlOutlined />,
}

function mapMenuItems(items: MenuItem[]) {
  return items.map((item) => {
    if (item.children && item.children.length > 0) {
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

function findOpenKeys(path: string, menu: MenuItem[]): string[] {
  for (const item of menu) {
    if (item.children) {
      for (const child of item.children) {
        if (child.path === path) {
          return [item.key]
        }
      }
    }
  }
  return []
}

export default function AppSidebar({ collapsed }: { collapsed: boolean }) {
  const location = useLocation()
  const navigate = useNavigate()

  const currentPath = location.pathname

  const defaultOpenKeys = findOpenKeys(currentPath, SIDEBAR_MENU)
  const [openKeys, setOpenKeys] = useState<string[]>(defaultOpenKeys)

  const findSelectedKey = (items: MenuItem[]): string => {
    for (const item of items) {
      if (item.path && (item.path === currentPath || currentPath.startsWith(item.path + '/'))) {
        return item.key
      }
      if (item.children) {
        for (const child of item.children) {
          if (child.path === currentPath) return child.key
        }
      }
    }
    return 'dashboard'
  }

  const selectedKey = findSelectedKey(SIDEBAR_MENU)

  const handleMenuClick = ({ key }: { key: string }) => {
    if (key === 'workbench') {
      const match = currentPath.match(/^\/audit\/workbench\/([^/]+)$/)
      if (match) {
        const step = new URLSearchParams(location.search).get('step')
        navigate(workbenchPath(match[1], parseWorkbenchStep(step, true)))
        return
      }
      navigate(ROUTES.WORKBENCH)
      return
    }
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
      // R67: Provide an accessible name for the navigation menu (WCAG 1.3.1)
      aria-label="主导航菜单"
      style={{ borderRight: 0, height: '100%', overflow: 'auto' }}
    />
  )
}