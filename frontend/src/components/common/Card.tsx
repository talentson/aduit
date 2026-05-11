import React from 'react'
import { Card as AntCard, type CardProps as AntCardProps } from 'antd'

interface CardProps extends AntCardProps {
  children: React.ReactNode
  title?: React.ReactNode
  bordered?: boolean
  hoverable?: boolean
}

export default function Card({
  children,
  title,
  bordered = true,
  hoverable = true,
  ...props
}: CardProps) {
  return (
    <AntCard
      title={title}
      bordered={bordered}
      hoverable={hoverable}
      {...props}
    >
      {children}
    </AntCard>
  )
}

// 导出Card的子组件
export const CardMeta = AntCard.Meta
