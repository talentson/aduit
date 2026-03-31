import { Layout, Dropdown, Avatar, Space, Badge, Input, message } from 'antd'
import type { MenuProps } from 'antd'
import {
  BellOutlined,
  UserOutlined,
  LogoutOutlined,
  SettingOutlined,
  SearchOutlined,
} from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { useAuthStore } from '../../store/authStore'
import { knowledgeAPI } from '../../services/api'

const { Header } = Layout

function AppHeader() {
  const navigate = useNavigate()
  const { user, logout } = useAuthStore()

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  const handleSearch = async (value: string) => {
    if (!value.trim()) return
    try {
      const response = await knowledgeAPI.search(value, 20)
      if (response.data?.data) {
        message.success(`找到 ${response.data.data.length} 条结果`)
        navigate(`/knowledge?search=${encodeURIComponent(value)}`)
      }
    } catch {
      message.error('搜索失败，请重试')
    }
  }

  const userMenuItems: MenuProps['items'] = [
    {
      key: 'profile',
      icon: <UserOutlined />,
      label: '个人中心',
    },
    {
      key: 'settings',
      icon: <SettingOutlined />,
      label: '系统设置',
      onClick: () => navigate('/settings'),
    },
    {
      type: 'divider',
    },
    {
      key: 'logout',
      icon: <LogoutOutlined />,
      label: '退出登录',
      onClick: handleLogout,
    },
  ]

  return (
    <Header className="app-header">
      <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
        <Input
          placeholder="搜索知识库..."
          prefix={<SearchOutlined style={{ color: '#bfbfbf' }} />}
          style={{ width: 300, borderRadius: 8 }}
          onSearch={handleSearch}
          allowClear
        />
      </div>

      <Space size={24}>
        <Badge count={5} size="small">
          <BellOutlined style={{ fontSize: 18, cursor: 'pointer' }} />
        </Badge>

        <Dropdown menu={{ items: userMenuItems }} placement="bottomRight">
          <Space style={{ cursor: 'pointer' }}>
            <Avatar
              size="small"
              icon={<UserOutlined />}
              style={{ backgroundColor: '#1890ff' }}
            />
            <span>{user?.full_name || user?.username || '用户'}</span>
          </Space>
        </Dropdown>
      </Space>
    </Header>
  )
}

export default AppHeader
