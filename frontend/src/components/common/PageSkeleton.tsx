import { Skeleton, Card, Row, Col } from 'antd'

interface PageSkeletonProps {
  rows?: number
  layout?: string
  headerTitle?: string
}

export default function PageSkeleton({ rows = 3, layout, headerTitle }: PageSkeletonProps) {
  return (
    <div style={{ padding: 24 }}>
      <Skeleton active paragraph={{ rows: 1 }} title={{ width: 200 }} />
      <Row gutter={[16, 16]} style={{ marginTop: 24 }}>
        {Array.from({ length: 4 }).map((_, i) => (
          <Col xs={24} sm={12} lg={6} key={i}>
            <Card><Skeleton active /></Card>
          </Col>
        ))}
      </Row>
      {Array.from({ length: rows }).map((_, i) => (
        <Card key={i} style={{ marginTop: 16 }}><Skeleton active paragraph={{ rows: 2 }} /></Card>
      ))}
    </div>
  )
}