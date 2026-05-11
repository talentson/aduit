import { Outlet } from 'react-router-dom'
import { Layout, Menu } from 'antd'
import { Link } from 'react-router-dom'
import { ROUTES } from '../../../lib/routes'
import { AuditOutlined, FileTextOutlined, DatabaseOutlined, SyncOutlined, SafetyOutlined } from '@ant-design/icons'

const { Sider, Content } = Layout

export default function AuditLayout() {
  return (
    <Layout style={{ minHeight: '100%' }}>
      <Sider width={200} style={{ background: '#fff' }}>
        <Menu
          mode="inline"
          defaultSelectedKeys={['projects']}
          style={{ height: '100%', borderRight: 0 }}
          items={[
            {
              key: 'projects',
              icon: <AuditOutlined />,
              label: <Link to={ROUTES.AUDIT_PROJECTS}>审计项目</Link>,
            },
            {
              key: 'working-paper',
              icon: <FileTextOutlined />,
              label: <Link to={ROUTES.AUDIT_WORKING_PAPER}>工作底稿</Link>,
            },
            {
              key: 'forensics',
              icon: <SafetyOutlined />,
              label: <Link to={ROUTES.AUDIT_FORENSICS}>审计取证</Link>,
            },
            {
              key: 'data-collection',
              icon: <DatabaseOutlined />,
              label: <Link to={ROUTES.AUDIT_DATA_COLLECTION}>数据收集</Link>,
            },
            {
              key: 'sync-status',
              icon: <SyncOutlined />,
              label: <Link to={ROUTES.AUDIT_SYNC_STATUS}>同步状态</Link>,
            },
          ]}
        />
      </Sider>
      <Content style={{ padding: '0 24px', minHeight: 280 }}>
        <Outlet />
      </Content>
    </Layout>
  )
}
