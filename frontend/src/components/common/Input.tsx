import { Input as AntInput, type InputProps as AntInputProps } from 'antd'

interface InputProps extends AntInputProps {
  fullWidth?: boolean
}

export default function Input({
  fullWidth = false,
  ...props
}: InputProps) {
  return (
    <AntInput
      style={{
        width: fullWidth ? '100%' : undefined,
        ...props.style,
      }}
      {...props}
    />
  )
}

// 导出Input的子组件
export const InputPassword = AntInput.Password
export const InputSearch = AntInput.Search
export const InputTextArea = AntInput.TextArea
export const InputNumber = (AntInput as any).Number
