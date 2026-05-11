import React from 'react'
import { Button as AntButton, type ButtonProps as AntButtonProps } from 'antd'

interface ButtonProps extends AntButtonProps {
  children: React.ReactNode
  size?: 'small' | 'middle' | 'large'
  fullWidth?: boolean
}

export default function Button({
  children,
  size = 'middle',
  fullWidth = false,
  ...props
}: ButtonProps) {
  return (
    <AntButton
      size={size}
      style={{
        width: fullWidth ? '100%' : undefined,
        ...props.style,
      }}
      {...props}
    >
      {children}
    </AntButton>
  )
}
