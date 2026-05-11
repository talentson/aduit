import api from './client'

export const documentAPI = {
  upload: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return api.post('/document/parse', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  list: (params?: { type?: string; limit?: number }) =>
    api.get('/document/list', { params }),
  getContent: (id: string) => api.get(`/document/${id}/content`),
  preview: (id: string) => api.get(`/document/${id}/preview`),
  download: (id: string) => {
    const baseURL = import.meta.env.VITE_API_BASE_URL || ''
    const url = `${baseURL}/api/v1/document/${id}/download`
    const link = document.createElement('a')
    link.href = url
    link.style.display = 'none'
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    return Promise.resolve({ success: true })
  },
  delete: (id: string) => api.delete(`/document/${id}`),
  generateReport: (data: { template: string; project_id: string }) =>
    api.post('/document/generate', data),
}
