import { useEffect, useState } from 'react'
import { Button, Select, Space } from 'antd'
import { useNavigate } from 'react-router-dom'
import { auditAPI } from '../../../api'
import { ROUTES } from '../../../lib/routes'
import { PageHeader } from '../../../components/common'
import WorkpaperPanel from '../components/WorkpaperPanel'
import styles from './WorkingPaper.module.css'

export default function WorkingPaper() {
  const navigate = useNavigate()
  const [projects, setProjects] = useState<{ id: string; name: string }[]>([])
  const [selectedProjectId, setSelectedProjectId] = useState<string | undefined>()

  useEffect(() => {
    void fetchProjects()
  }, [])

  const fetchProjects = async () => {
    try {
      const response = await auditAPI.list({ page: 1, page_size: 100 })
      const items = ((response as { data?: { items?: { id: string; name: string }[] }; items?: { id: string; name: string }[] })?.data?.items
        || (response as { items?: { id: string; name: string }[] })?.items
        || []) as { id: string; name: string }[]
      const projectList = items.map((p) => ({ id: p.id, name: p.name }))
      setProjects(projectList)
      if (projectList.length > 0 && !selectedProjectId) {
        setSelectedProjectId(projectList[0]!.id)
      }
    } catch {
      setProjects([])
    }
  }

  return (
    <div className={styles.container}>
      <PageHeader
        title="审计工作底稿"
        extra={
          <Space>
            <Select
              placeholder="选择审计项目"
              style={{ width: 240 }}
              value={selectedProjectId}
              onChange={(v) => setSelectedProjectId(v)}
              options={projects.map((p) => ({ value: p.id, label: p.name }))}
              showSearch
              optionFilterProp="label"
            />
            <Button onClick={() => navigate(ROUTES.FORENSICS)}>查看取证</Button>
          </Space>
        }
      />
      {selectedProjectId ? (
        <div className={styles.section}>
          <WorkpaperPanel projectId={selectedProjectId} />
        </div>
      ) : null}
    </div>
  )
}
