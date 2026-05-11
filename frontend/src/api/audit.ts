import api from './client'

export const auditAPI = {
  getProjects: () => api.get('/audit/projects'),
  getProject: (id: string) => api.get(`/audit/projects/${id}`),
  createProject: (data: Record<string, any>) => api.post('/audit/projects', data),
  analyze: (projectId: string, documents: File[]) => {
    const formData = new FormData()
    documents.forEach((doc) => formData.append('files', doc))
    return api.post(`/audit/projects/${projectId}/analyze`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  getIssues: (projectId: string) => api.get(`/audit/projects/${projectId}/issues`),
  updateIssue: (issueId: string, data: Record<string, any>) =>
    api.put(`/audit/issues/${issueId}`, data),
}

export const forensicsAPI = {
  create: (data: Record<string, any>) => api.post('/forensics/', data),
  list: (params?: Record<string, any>) => api.get('/forensics/', { params }),
  getById: (id: string) => api.get(`/forensics/${id}`),
  update: (id: string, data: Record<string, any>) => api.put(`/forensics/${id}`, data),
  delete: (id: string) => api.delete(`/forensics/${id}`),
  generateLegalProvisions: (id: string) => api.post(`/forensics/${id}/legal-provisions`),
  getAIAssistance: (id: string, query: string) => api.post(`/forensics/${id}/ai-assistance`, { query }),
}

export const workingPaperAPI = {
  generateFromForensics: (forensicsId: string, template?: string) =>
    api.post('/working-paper/from-forensics', null, { params: { forensics_id: forensicsId, template } }),
  generateCustom: (data: Record<string, any>) => api.post('/working-paper/custom', data),
  getTemplates: () => api.get('/working-paper/templates'),
  list: (params?: Record<string, any>) => api.get('/working-paper', { params }),
  getById: (id: string) => api.get(`/working-paper/${id}`),
  update: (id: string, data: Record<string, any>) => api.put(`/working-paper/${id}`, data),
  delete: (id: string) => api.delete(`/working-paper/${id}`),
}
