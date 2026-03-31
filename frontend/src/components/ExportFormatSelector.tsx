import React, { useState } from 'react'
import { Card, Radio, Button, Space, Typography, Alert, Progress } from 'antd'
import { DownloadOutlined, FileWordOutlined, FilePdfOutlined, FileTextOutlined, Html5Outlined } from '@ant-design/icons'
import axios from 'axios'

const { Title, Text } = Typography

interface ExportFormat {
  format: string
  name: string
  extension: string
  icon: React.ReactNode
}

const EXPORT_FORMATS: ExportFormat[] = [
  { format: 'docx', name: 'Word文档', extension: '.docx', icon: <FileWordOutlined /> },
  { format: 'pdf', name: 'PDF文档', extension: '.pdf', icon: <FilePdfOutlined /> },
  { format: 'html', name: '网页', extension: '.html', icon: <Html5Outlined /> },
  { format: 'txt', name: '纯文本', extension: '.txt', icon: <FileTextOutlined /> },
]

interface ExportFormatSelectorProps {
  content: string
  title: string
  onExportStart?: () => void
  onExportComplete?: (result: any) => void
  onExportError?: (error: string) => void
}

const ExportFormatSelector: React.FC<ExportFormatSelectorProps> = ({
  content,
  title,
  onExportStart,
  onExportComplete,
  onExportError,
}) => {
  const [selectedFormat, setSelectedFormat] = useState('docx')
  const [exporting, setExporting] = useState(false)
  const [progress, setProgress] = useState(0)
  const [error, setError] = useState<string | null>(null)

  const handleExport = async () => {
    if (!content) {
      setError('没有可导出的内容')
      return
    }

    setExporting(true)
    setProgress(0)
    setError(null)

    if (onExportStart) {
      onExportStart()
    }

    try {
      setProgress(30)

      const response = await axios.post('/api/v1/documents/export', {
        content,
        title,
        format: selectedFormat,
      })

      setProgress(100)

      if (response.data.success) {
        if (onExportComplete) {
          onExportComplete(response.data)
        }
      } else {
        throw new Error(response.data.error || '导出失败')
      }
    } catch (err: any) {
      const errorMsg = err.response?.data?.detail || err.message || '导出失败'
      setError(errorMsg)
      if (onExportError) {
        onExportError(errorMsg)
      }
    } finally {
      setExporting(false)
    }
  }

  return (
    <Card
      title={
        <Space>
          <DownloadOutlined />
          <span>导出格式</span>
        </Space>
      }
    >
      {error && (
        <Alert
          message={error}
          type="error"
          showIcon
          closable
          onClose={() => setError(null)}
          style={{ marginBottom: 16 }}
        />
      )}

      <div style={{ marginBottom: 16 }}>
        <Title level={5}>选择导出格式</Title>
        <Radio.Group
          value={selectedFormat}
          onChange={e => setSelectedFormat(e.target.value)}
          style={{ width: '100%' }}
        >
          <Space direction="vertical" style={{ width: '100%' }}>
            {EXPORT_FORMATS.map(format => (
              <Radio key={format.format} value={format.format}>
                <Space>
                  {format.icon}
                  <span>{format.name}</span>
                  <Text type="secondary">({format.extension})</Text>
                </Space>
              </Radio>
            ))}
          </Space>
        </Radio.Group>
      </div>

      {exporting && (
        <Progress
          percent={progress}
          status="active"
          style={{ marginBottom: 16 }}
        />
      )}

      <Button
        type="primary"
        icon={<DownloadOutlined />}
        onClick={handleExport}
        loading={exporting}
        disabled={!content}
        block
      >
        {exporting ? '导出中...' : `导出为${EXPORT_FORMATS.find(f => f.format === selectedFormat)?.name}`}
      </Button>
    </Card>
  )
}

export default ExportFormatSelector
