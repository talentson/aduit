import { useState, useEffect, useCallback, useRef, useMemo } from 'react'
import { Modal, Input, List, Tag, Spin, Empty, Divider } from 'antd'
import {
  SearchOutlined,
  ProjectOutlined,
  FileTextOutlined,
  BookOutlined,
} from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { auditAPI, documentAPI, knowledgeAPI } from '../../api'
import type { AuditProject, Document as DocumentType, KnowledgeSearchResult } from '../../types'
import { ROUTES } from '../../lib/routes'

interface SearchResultItem {
  id: string
  type: 'project' | 'document' | 'knowledge'
  title: string
  description?: string
  subtitle?: string
}

interface GlobalSearchProps {
  open: boolean
  onClose: () => void
}

export default function GlobalSearch({ open, onClose }: GlobalSearchProps) {
  const [keyword, setKeyword] = useState('')
  const [loading, setLoading] = useState(false)
  const [projects, setProjects] = useState<AuditProject[]>([])
  const [documents, setDocuments] = useState<DocumentType[]>([])
  const [knowledge, setKnowledge] = useState<KnowledgeSearchResult[]>([])
  const [hasSearched, setHasSearched] = useState(false)
  const navigate = useNavigate()
  const inputRef = useRef<any>(null)

  useEffect(() => {
    if (open && inputRef.current) {
      setTimeout(() => inputRef.current?.focus(), 100)
    }
  }, [open])

  useEffect(() => {
    if (!open) {
      setKeyword('')
      setProjects([])
      setDocuments([])
      setKnowledge([])
      setHasSearched(false)
    }
  }, [open])

  const performSearch = useCallback(async (searchKeyword: string) => {
    if (!searchKeyword.trim()) {
      setProjects([])
      setDocuments([])
      setKnowledge([])
      setHasSearched(false)
      return
    }

    setLoading(true)
    setHasSearched(true)

    try {
      const [projectsRes, documentsRes, knowledgeRes] = await Promise.allSettled([
        auditAPI.list({ page_size: 10 }),
        documentAPI.list(),
        knowledgeAPI.search({ keyword: searchKeyword, limit: 10 }),
      ])

      if (projectsRes.status === 'fulfilled') {
        const projectData = (projectsRes.value as any)?.data || projectsRes.value || []
        const projectList = Array.isArray(projectData) ? projectData : (projectData.items || [])
        const filtered = projectList.filter((p: AuditProject) =>
          p.name.toLowerCase().includes(searchKeyword.toLowerCase()) ||
          (p.description && p.description.toLowerCase().includes(searchKeyword.toLowerCase()))
        )
        setProjects(filtered.slice(0, 5))
      } else {
        setProjects([])
      }

      if (documentsRes.status === 'fulfilled') {
        const docData = (documentsRes.value as any)?.data || documentsRes.value || []
        const docList = Array.isArray(docData) ? docData : (docData.items || [])
        const filtered = docList.filter((d: DocumentType) =>
          (d.filename || d.name || '').toLowerCase().includes(searchKeyword.toLowerCase())
        )
        setDocuments(filtered.slice(0, 5))
      } else {
        setDocuments([])
      }

      if (knowledgeRes.status === 'fulfilled') {
        const knowledgeData = (knowledgeRes.value as any)?.data || knowledgeRes.value
        const results = knowledgeData?.results || knowledgeData?.items || []
        setKnowledge(results.slice(0, 5))
      } else {
        setKnowledge([])
      }
    } catch {
      setProjects([])
      setDocuments([])
      setKnowledge([])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const timer = setTimeout(() => {
      performSearch(keyword)
    }, 300)

    return () => clearTimeout(timer)
  }, [keyword, performSearch])

  const handleItemClick = (item: SearchResultItem) => {
    onClose()
    switch (item.type) {
      case 'project':
        navigate(ROUTES.PROJECTS)
        break
      case 'document':
        navigate(ROUTES.DOCUMENTS)
        break
      case 'knowledge':
        navigate(ROUTES.KNOWLEDGE)
        break
    }
  }

  const renderResultSection = (
    type: 'project' | 'document' | 'knowledge',
    icon: React.ReactNode,
    title: string,
    items: (AuditProject | DocumentType | KnowledgeSearchResult)[],
  ) => {
    if (items.length === 0) return null

    const mappedItems: SearchResultItem[] = items.map((item: any) => ({
      id: item.id,
      type,
      title: item.name || item.filename || item.title || '未命名',
      description: item.description || item.content?.slice(0, 100),
      subtitle: item.category || item.status,
    }))

    return (
      <div key={type}>
        <Divider orientation="left" style={{ margin: '8px 0', fontSize: '12px' }}>
          {icon} {title}
        </Divider>
        <List
          size="small"
          dataSource={mappedItems}
          renderItem={(item) => (
            <List.Item
              style={{ cursor: 'pointer', padding: '8px 12px' }}
              onClick={() => handleItemClick(item)}
              className="search-result-item"
            >
              <List.Item.Meta
                avatar={icon}
                title={
                  <span style={{ fontSize: '14px' }}>
                    {item.title}
                    {item.subtitle && (
                      <Tag color="blue" style={{ marginLeft: 8, fontSize: '11px' }}>
                        {item.subtitle}
                      </Tag>
                    )}
                  </span>
                }
                description={
                  item.description && (
                    <span style={{ fontSize: '12px', color: '#999' }}>
                      {item.description}
                    </span>
                  )
                }
              />
            </List.Item>
          )}
        />
      </div>
    )
  }

  const hasResults = projects.length > 0 || documents.length > 0 || knowledge.length > 0
  const showEmpty = hasSearched && !loading && !hasResults && keyword.trim()

  return (
    <Modal
      open={open}
      onCancel={onClose}
      footer={null}
      width={640}
      closable={false}
      styles={{
        body: { padding: 0, maxHeight: '70vh', overflow: 'auto' },
        header: { display: 'none' },
      }}
    >
      <div style={{ padding: '16px', borderBottom: '1px solid #f0f0f0', position: 'sticky', top: 0, background: '#fff', zIndex: 1 }}>
        <Input
          ref={inputRef}
          prefix={<SearchOutlined style={{ color: '#bfbfbf' }} />}
          placeholder="搜索项目、文档、知识库..."
          value={keyword}
          onChange={(e) => setKeyword(e.target.value)}
          size="large"
          bordered={false}
          style={{ fontSize: '16px' }}
        />
      </div>

      <div style={{ padding: loading ? '24px' : '0 8px 8px' }}>
        {loading && (
          <div style={{ textAlign: 'center', padding: '40px' }}>
            <Spin tip="搜索中..." />
          </div>
        )}

        {showEmpty && (
          <div style={{ padding: '40px 0' }}>
            <Empty description="未找到相关结果" />
          </div>
        )}

        {!loading && !showEmpty && keyword.trim() && (
          <>
            {renderResultSection('project', <ProjectOutlined style={{ color: '#1890ff' }} />, '审计项目', projects)}
            {renderResultSection('document', <FileTextOutlined style={{ color: '#52c41a' }} />, '文档', documents)}
            {renderResultSection('knowledge', <BookOutlined style={{ color: '#722ed1' }} />, '知识库', knowledge)}
          </>
        )}

        {!loading && !keyword.trim() && (
          <div style={{ padding: '40px 0', textAlign: 'center', color: '#999' }}>
            <SearchOutlined style={{ fontSize: '32px', marginBottom: '8px' }} />
            <div>输入关键词开始搜索</div>
            <div style={{ fontSize: '12px', marginTop: '4px' }}>支持搜索项目、文档、知识库</div>
          </div>
        )}
      </div>
    </Modal>
  )
}

let hotkeyListenerRegistered = false
let globalSetIsOpen: ((fn: boolean | ((prev: boolean) => boolean)) => void) | null = null

export function useGlobalSearchHotkey() {
  const [isOpen, setIsOpen] = useState(false)

  const open = useCallback(() => {
    setIsOpen(true)
  }, [])

  const close = useCallback(() => {
    setIsOpen(false)
  }, [])

  useEffect(() => {
    globalSetIsOpen = setIsOpen

    if (hotkeyListenerRegistered) {
      return
    }
    hotkeyListenerRegistered = true

    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault()
        globalSetIsOpen?.((prev) => !prev)
      }
      if (e.key === 'Escape') {
        globalSetIsOpen?.(false)
      }
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => {
      window.removeEventListener('keydown', handleKeyDown)
      hotkeyListenerRegistered = false
      globalSetIsOpen = null
    }
  }, [])

  return useMemo(() => ({ open: isOpen, close, openSearch: open }), [isOpen, close, open])
}
