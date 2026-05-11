import { Outlet } from 'react-router-dom'
import { Layout, Menu } from 'antd'
import { Link } from 'react-router-dom'
import { ROUTES } from '../../../lib/routes'
import { CheckCircleOutlined, TeamOutlined, FileSearchOutlined, FileTextOutlined } from '@ant-design/icons'

const { Sider, Content } = Layout

export default function BidReviewLayout() {
  return (
    <Layout style={{ minHeight: '100%' }}>
      <Sider width={200} style={{ background: '#fff' }}>
        <Menu
          mode="inline"
          defaultSelectedKeys={['compliance']}
          style={{ height: '100%', borderRight: 0 }}
          items={[
            {
              key: 'compliance',
              icon: <CheckCircleOutlined />,
              label: <Link to={ROUTES.BID_REVIEW_COMPLIANCE}>合规审查</Link>,
            },
            {
              key: 'collusion',
              icon: <TeamOutlined />,
              label: <Link to={ROUTES.BID_REVIEW_COLLUSION}>串通投标</Link>,
            },
            {
              key: 'full',
              icon: <FileSearchOutlined />,
              label: <Link to={ROUTES.BID_REVIEW_FULL}>全面审查</Link>,
            },
            {
              key: 'reports',
              icon: <FileTextOutlined />,
              label: <Link to={ROUTES.BID_REVIEW_REPORTS}>审查报告</Link>,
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