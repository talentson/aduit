import { Card, Statistic } from 'antd'
import React from 'react'

export interface MetricCardProps {
  title: string
  value: number | string
  prefix?: React.ReactNode
  suffix?: React.ReactNode
  precision?: number
  valueStyle?: React.CSSProperties
  loading?: boolean
  trend?: 'up' | 'down'
  trendValue?: string
}

export default function MetricCard({
  title,
  value,
  prefix,
  suffix,
  precision,
  valueStyle,
  loading = false,
}: MetricCardProps) {
  return (
    <Card loading={loading} bordered={false} hoverable>
      <Statistic
        title={title}
        value={value}
        prefix={prefix}
        suffix={suffix}
        precision={precision}
        valueStyle={{ fontSize: 28, fontWeight: 600, ...valueStyle }}
      />
    </Card>
  )
}
