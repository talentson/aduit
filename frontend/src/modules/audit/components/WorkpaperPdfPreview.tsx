import { useState } from 'react'
import { Button, Space } from 'antd'
import { Document, Page, pdfjs } from 'react-pdf'
import 'react-pdf/dist/Page/AnnotationLayer.css'
import 'react-pdf/dist/Page/TextLayer.css'
import pdfWorkerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'

pdfjs.GlobalWorkerOptions.workerSrc = pdfWorkerUrl

export default function WorkpaperPdfPreview({
  blobUrl,
  onError,
}: {
  blobUrl: string
  onError: (message: string) => void
}) {
  const [pageNumber, setPageNumber] = useState(1)
  const [pages, setPages] = useState(0)

  return (
    <div>
      <Space wrap style={{ marginBottom: 12 }}>
        <Button size="small" disabled={pageNumber <= 1} onClick={() => setPageNumber((page) => page - 1)}>上一页</Button>
        <span>第 {pageNumber} / {pages || '—'} 页</span>
        <Button size="small" disabled={!pages || pageNumber >= pages} onClick={() => setPageNumber((page) => page + 1)}>下一页</Button>
      </Space>
      <Document
        file={blobUrl}
        loading="正在加载 PDF…"
        onLoadSuccess={({ numPages }) => {
          setPages(numPages)
          setPageNumber(1)
        }}
        onLoadError={(error) => onError(error.message)}
      >
        <Page
          pageNumber={pageNumber}
          width={Math.min(760, window.innerWidth - 100)}
          renderAnnotationLayer={false}
          renderTextLayer
          loading="正在渲染当前页…"
        />
      </Document>
    </div>
  )
}
