import { Outlet } from 'react-router-dom'
import { Layout, Menu } from 'antd'
import { Link } from 'react-router-dom'
import { ROUTES } from '../../../lib/routes'
import { BookOutlined, DatabaseOutlined } from '@ant-design/icons'

const { Sider, Content } = Layout

export default function KnowledgeLayout() {
  return (
    <Layout style={{ minHeight: '100%' }}>
      <Sider width={200} style={{ background: '#fff' }}>
        <Menu
          mode="inline"
          defaultSelectedKeys={['base']}
          style={{ height: '100%', borderRight: 0 }}
          items={[
            {
              key: 'base',
              icon: <BookOutlined />,
              label: <Link to={ROUTES.KNOWLEDGE_BASE}>知识库</Link>,
            },
            {
              key: 'graph',
              icon: <DatabaseOutlined />,
              label: <Link to={ROUTES.KNOWLEDGE_GRAPH}>知识图谱</Link>,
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