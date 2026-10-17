import { useState } from 'react'
import { FloatButton } from 'antd'
import { MessageOutlined } from '@ant-design/icons'
import FeedbackModal from './FeedbackModal'

/**
 * 浮动反馈按钮 - 固定在页面右下角
 * 点击后打开反馈弹窗
 */
export default function FeedbackButton() {
  const [open, setOpen] = useState(false)

  return (
    <>
      <FloatButton
        icon={<MessageOutlined />}
        tooltip="意见反馈"
        type="primary"
        onClick={() => setOpen(true)}
        aria-label="打开意见反馈"
      />
      <FeedbackModal open={open} onClose={() => setOpen(false)} />
    </>
  )
}
