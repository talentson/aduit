import { Upload, Button, message } from 'antd'
import { UploadOutlined } from '@ant-design/icons'
import type { UploadFile } from 'antd'
import { useState } from 'react'

export interface UploadCardProps {
  accept?: string
  maxSize?: number
  onUploadStart?: () => void
  onUploadComplete?: () => void
  onUploadError?: (error: Error) => void
  onFilesReady?: (files: File[]) => void
  disabled?: boolean
}

function UploadCard({
  accept,
  maxSize = 50,
  onUploadStart,
  onUploadComplete,
  onUploadError,
  onFilesReady,
  disabled = false,
}: UploadCardProps) {
  const [fileList, setFileList] = useState<UploadFile[]>([])

  const handleChange = (info: any) => {
    setFileList(info.fileList)
    if (info.file.status === 'uploading') {
      onUploadStart?.()
    } else if (info.file.status === 'done') {
      onUploadComplete?.()
    } else if (info.file.status === 'error') {
      onUploadError?.(new Error(info.file.error?.message ?? '上传失败'))
    }
  }

  const beforeUpload = (file: File) => {
    if (file.size / 1024 / 1024 > maxSize) {
      message.error(`文件大小不能超过 ${maxSize}MB`)
      return Upload.LIST_IGNORE
    }
    if (onFilesReady) {
      onFilesReady([file])
      return false
    }
    return true
  }

  return (
    <Upload.Dragger
      accept={accept}
      fileList={fileList}
      beforeUpload={beforeUpload}
      onChange={handleChange}
      disabled={disabled}
      customRequest={({ onSuccess }) => onSuccess?.('ok')}
    >
      <p className="ant-upload-drag-icon">
        <UploadOutlined style={{ fontSize: 32, color: '#1890ff' }} />
      </p>
      <p className="ant-upload-text">点击或拖拽文件到此区域上传</p>
      <p className="ant-upload-hint">支持单个或批量上传</p>
    </Upload.Dragger>
  )
}

export default UploadCard
