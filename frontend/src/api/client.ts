import axios, { AxiosInstance, AxiosError, InternalAxiosRequestConfig } from 'axios'
import { message } from 'antd'
import { useAuthStore } from '../stores/auth'

const getBaseURL = () => {
  if (import.meta.env.VITE_API_BASE_URL && import.meta.env.VITE_API_BASE_URL !== '') {
    return `${import.meta.env.VITE_API_BASE_URL}/api/v1`
  }
  return '/api/v1'
}

const api: AxiosInstance = axios.create({
  baseURL: getBaseURL(),
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
})

api.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = useAuthStore.getState().token
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  (error: AxiosError) => Promise.reject(error)
)

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    if (error.response?.status === 401) {
      useAuthStore.getState().logout()
      window.location.href = '/login'
      message.error('登录已过期，请重新登录')
    } else if (error.response?.status === 500) {
      message.error('服务器内部错误')
    } else if (error.code === 'ECONNABORTED') {
      message.error('请求超时')
    } else if (!error.response) {
      message.error('网络连接失败')
    }
    return Promise.reject(error)
  }
)

export default api
