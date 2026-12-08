import { useEffect, useState } from 'react'
import { Select } from 'antd'
import { auditAPI } from '../../../api'
import { PageHeader } from '../../../components/common'
import ForensicsPanel from '../components/ForensicsPanel'
import styles from './Forensics.module.css'

export default function Forensics() {
  const [projects, setProjects] = useState<{ id: string; name: string }[]>([])
  const [selectedProjectId, setSelectedProjectId] = useState<string | undefined>()
  const [projectMap, setProjectMap] = useState<Record<string, string>>({})

  useEffect(() => {
    void fetchProjects()
  }, [])

  const fetchProjects = async () => {
    try {
      const response = await auditAPI.list({ page: 1, page_size: 100 }) as {
        items?: { id: string; name?: string; project_name?: string }[]
        data?: { items?: { id: string; name?: string; project_name?: string }[] }
      } | { id: string; name?: string; project_name?: string }[]
      const items = (!Array.isArray(response) && Array.isArray(response?.items)) ? response.items
        : (!Array.isArray(response) && Array.isArray(response?.data?.items)) ? response.data.items
        : Array.isArray(response) ? response : []
      const projectList = items.map((p) => ({ id: p.id, name: p.name || p.project_name || '' }))
      setProjects(projectList)
      const map: Record<string, string> = {}
      projectList.forEach((p) => { map[p.id] = p.name })
      setProjectMap(map)
      if (projectList.length > 0 && !selectedProjectId) {
        setSelectedProjectId(projectList[0]!.id)
      }
    } catch {
      setProjects([])
    }
  }

  const selectedName = selectedProjectId ? projectMap[selectedProjectId] : undefined

  return (
    <div className={styles.container}>
      <PageHeader
        title="审计取证单管理"
        extra={
          <Select
            placeholder="选择审计项目"
            style={{ width: 240 }}
            value={selectedProjectId}
            onChange={(v) => setSelectedProjectId(v)}
            options={projects.map((p) => ({ value: p.id, label: p.name }))}
            showSearch
            optionFilterProp="label"
          />
        }
      />
      {selectedProjectId ? (
        <div className={styles.section}>
          <ForensicsPanel
            projectId={selectedProjectId}
            projectName={selectedName}
          />
        </div>
      ) : null}
    </div>
  )
}
