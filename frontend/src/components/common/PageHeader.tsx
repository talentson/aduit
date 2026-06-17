import React from 'react'
import { Typography, Breadcrumb, Space } from 'antd'
import { useNavigate } from 'react-router-dom'
import styles from './PageHeader.module.css'

const { Title } = Typography

export interface PageHeaderProps {
  title: string
  subtitle?: string
  breadcrumbs?: { title: string; path?: string }[]
  extra?: React.ReactNode
}

export default function PageHeader({ title, subtitle, breadcrumbs, extra }: PageHeaderProps) {
  const navigate = useNavigate()

  const items = [
    { title: '首页', path: '/dashboard' },
    ...(breadcrumbs || [])
      .filter((b): b is { title: string; path: string } => b.path !== undefined)
      .map((b) => ({ title: b.title, path: b.path })),
  ]

  return (
    <div className={styles.header}>
      <div className={styles.breadcrumb}>
        <Breadcrumb
          items={items}
          itemRender={(route) =>
            route.path ? (
              <span
                style={{ cursor: 'pointer' }}
                onClick={() => navigate(route.path!)}
              >
                {route.title}
              </span>
            ) : (
              <span>{route.title}</span>
            )
          }
        />
      </div>
      <div className={styles.content}>
        <div>
          <Title level={3} className={styles.title ?? ''}>
            {title}
          </Title>
          {subtitle && <p className={styles.subtitle}>{subtitle}</p>}
        </div>
        {extra && <Space>{extra}</Space>}
      </div>
    </div>
  )
}
