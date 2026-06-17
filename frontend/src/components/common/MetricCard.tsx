import { Card, Statistic } from 'antd'
import type { StatisticProps } from 'antd'

export interface MetricCardProps {
  title: string
  value: React.ReactNode
  prefix?: React.ReactNode
  suffix?: React.ReactNode
  valueStyle?: React.CSSProperties
}

function MetricCard({ title, value, prefix, suffix, valueStyle }: MetricCardProps) {
  return (
    <Card>
      <Statistic
        title={title}
        value={value as StatisticProps['value']}
        prefix={prefix}
        suffix={suffix}
        valueStyle={valueStyle}
      />
    </Card>
  )
}

export default MetricCard
