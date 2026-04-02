import { Upload, message, Typography } from 'antd'
import { InboxOutlined } from '@ant-design/icons'
import type { UploadFile, UploadProps } from 'antd'
import { useState } from 'react'
import styles from './UploadCard.module.css'

const { Dragger } = Upload
const { Text } = Typography

export interface UploadCardProps {
  accept?: string
  maxSize?: number
  multiple?: boolean
  onFilesReady?: (files: File[]) => void
  onUploadStart?: () => void
  onUploadComplete?: (response: unknown) => void
  onUploadError?: (error: Error) => void
  uploadAction?: string
  headers?: Record<string, string>
  disabled?: boolean
}

export default function UploadCard({
  accept = '.doc,.docx,.xls,.xlsx,.pdf,.png,.jpg,.jpeg',
  maxSize = 50,
  multiple = true,
  onFilesReady,
  onUploadStart,
  uploadAction,
  headers,
  disabled = false,
}: UploadCardProps) {
  const [fileList, setFileList] = useState<UploadFile[]>([])

  const props: UploadProps = {
    name: 'file',
    multiple,
    accept,
    action: uploadAction || '/api/v1/upload',
    headers,
    fileList,
    disabled,
    beforeUpload(file) {
      const isWithinSize = file.size / 1024 / 1024 < maxSize
      if (!isWithinSize) {
        message.error(`${file.name} 超过 ${maxSize}MB 限制`)
        return Upload.LIST_IGNORE
      }
      if (onFilesReady) {
        onFilesReady([file])
      }
      return true
    },
    onChange(info) {
      setFileList(info.fileList.slice(-5))
      if (info.file.status === 'uploading' && !onUploadStart) return
      if (info.file.status === 'uploading') onUploadStart?.()
      if (info.file.status === 'done') {
        message.success(`${info.file.name} 上传成功`)
      } else if (info.file.status === 'error') {
        message.error(`${info.file.name} 上传失败`)
      }
    },
  }

  return (
    <Dragger {...props} className={styles.dragger}>
      <p className="ant-upload-drag-icon">
        <InboxOutlined />
      </p>
      <p className="ant-upload-text">点击或拖拽文件到此区域上传</p>
      <p className="ant-upload-hint">
        支持 {accept}，单个文件不超过 {maxSize}MB
      </p>
      {fileList.length > 0 && (
        <Text type="secondary" className={styles.fileCount}>
          已选择 {fileList.length} 个文件
        </Text>
      )}
    </Dragger>
  )
}
