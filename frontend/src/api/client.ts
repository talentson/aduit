import axios, { type AxiosInstance } from 'axios'
import { useAuthStore, isAboutToExpire } from '../stores/auth'

// R71: 重试配置 — 5xx/网络错误自动重试(GET/HEAD/OPTIONS,最多 2 次,指数退避)
const RETRYABLE_STATUS = new Set([408, 425, 429, 500, 502, 503, 504])
const RETRYABLE_METHODS = new Set(['get', 'head', 'options'])
const MAX_RETRIES = 2
const BASE_BACKOFF_MS = 300

// 后端 access_token 有效期（秒），与后端 access_token_expire_minutes=30 保持一致
const ACCESS_TOKEN_EXPIRES_IN = 1800

async function sleep(ms: number) {
  return new Promise((r) => setTimeout(r, ms))
}

// Override HTTP method return types so api.get<T>() returns Promise<T>
// (axios normally returns AxiosResponse<T>, but our response interceptor unwraps it)
interface ApiClient extends AxiosInstance {
  get<T = any, R = T>(url: string, config?: any): Promise<R>
  post<T = any, R = T>(url: string, data?: any, config?: any): Promise<R>
  put<T = any, R = T>(url: string, data?: any, config?: any): Promise<R>
  delete<T = any, R = T>(url: string, config?: any): Promise<R>
  patch<T = any, R = T>(url: string, data?: any, config?: any): Promise<R>
}

const instance = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
})

// Token refresh lock mechanism - prevents concurrent refresh requests
let isRefreshing = false
let failedQueue: Array<{ resolve: (value?: any) => void; reject: (error: any) => void }> = []

const processQueue = (error: any, token: string | null = null) => {
  failedQueue.forEach(prom => {
    if (error) prom.reject(error)
    else prom.resolve(token)
  })
  failedQueue = []
}

// Request interceptor - add auth token, refresh if needed
instance.interceptors.request.use(
  async (config) => {
    const { token, refreshToken, tokenExpiresAt } = useAuthStore.getState()

    // Skip refresh for auth endpoints
    if (config.url?.startsWith('/auth/')) {
      if (token) {
        config.headers.Authorization = `Bearer ${token}`
      }
      return config
    }

    // Try to refresh if token is about to expire
    if (token && refreshToken && isAboutToExpire(tokenExpiresAt)) {
      if (!isRefreshing) {
        isRefreshing = true
        try {
          // 使用 instance 的 baseURL 确保 refresh 请求发往正确的后端地址
          const baseURL = instance.defaults.baseURL || '/api/v1'
          const response = await axios.post(
            `${baseURL}/auth/refresh`,
            { refresh_token: refreshToken },
          )
          // 兼容后端 api_success 包装: { code: 0, data: { access_token: ... } } 或裸 { access_token: ... }
          const body = response.data
          const newToken = body?.data?.access_token || body?.access_token
          if (newToken) {
            // 使用与后端一致的 token 有效期（30分钟=1800秒）
            useAuthStore.getState().refreshTokenSuccess(newToken, ACCESS_TOKEN_EXPIRES_IN)
            config.headers.Authorization = `Bearer ${newToken}`
          }
          processQueue(null, newToken)
        } catch (err) {
          processQueue(err, null)
          useAuthStore.getState().logout()
          window.location.href = '/login'
          return Promise.reject(err)
        } finally {
          isRefreshing = false
        }
      } else {
        // Another refresh is in progress, queue this request
        return new Promise((resolve, reject) => {
          failedQueue.push({
            resolve: (token) => {
              if (token) config.headers.Authorization = `Bearer ${token}`
              resolve(config)
            },
            reject,
          })
        })
      }
    } else {
      const currentToken = useAuthStore.getState().token
      if (currentToken) {
        config.headers.Authorization = `Bearer ${currentToken}`
      }
    }
    return config
  },
  (error) => Promise.reject(error),
)

// Response interceptor - unwrap backend wrapper { code: 0, data: ... }
// 关键:把 body.meta 合并到 body.data 顶层,避免 next_cursor/total 丢失
// 同时保留 __meta 私有字段供高级消费者访问原始 meta
// Round 16: 统一处理 code != 0 的业务错误,抛出含 message 的 Error
// R71: 5xx/网络错误自动重试(指数退避)
// R72: 标记 _retried 防止循环重试
instance.interceptors.response.use(
  (response) => {
    const body = response.data
    if (body && typeof body === 'object' && 'code' in body) {
      // Round 16: 业务错误(code != 0)必须 reject,而不是静默返回
      if (body.code !== 0) {
        const message = body.message || `业务错误 code=${body.code}`
        const err = new Error(message) as Error & { code?: number; data?: unknown }
        err.code = body.code
        err.data = body.data
        return Promise.reject(err)
      }
      // code === 0 业务成功
      if (
        body.meta &&
        body.data &&
        typeof body.data === 'object' &&
        !Array.isArray(body.data)
      ) {
        return { ...body.data, ...body.meta, __meta: body.meta }
      }
      if (body.meta) {
        return { items: body.data, __meta: body.meta }
      }
      return body.data
    }
    // 兼容裸返回(无 code 包装)
    return body
  },
  async (error) => {
    const originalRequest = error.config

    // R71: 自动重试(5xx + 网络错误 + 幂等方法)
    const status = error.response?.status
    const method = (originalRequest?.method || 'get').toLowerCase()
    const retryCount = originalRequest?._retryCount || 0
    const isNetworkError = !error.response
    const isRetryableStatus = status && RETRYABLE_STATUS.has(status)
    const isIdempotent = RETRYABLE_METHODS.has(method)
    if (
      originalRequest &&
      isIdempotent &&
      retryCount < MAX_RETRIES &&
      (isNetworkError || isRetryableStatus)
    ) {
      originalRequest._retryCount = retryCount + 1
      const backoff = BASE_BACKOFF_MS * Math.pow(2, retryCount)
      await sleep(backoff)
      return instance(originalRequest)
    }

    if (error.response?.status === 401 && !originalRequest._retry) {
      originalRequest._retry = true
      const { refreshToken } = useAuthStore.getState()
      if (refreshToken) {
        try {
          // 使用 instance 的 baseURL 确保 refresh 请求发往正确的后端地址
          const baseURL = instance.defaults.baseURL || '/api/v1'
          const response = await axios.post(
            `${baseURL}/auth/refresh`,
            { refresh_token: refreshToken },
          )
          // 兼容后端 api_success 包装: { code: 0, data: { access_token: ... } } 或裸 { access_token: ... }
          const body = response.data
          const newToken = body?.data?.access_token || body?.access_token
          if (newToken) {
            // 使用与后端一致的 token 有效期（30分钟=1800秒）
            useAuthStore.getState().refreshTokenSuccess(newToken, ACCESS_TOKEN_EXPIRES_IN)
            originalRequest.headers.Authorization = `Bearer ${newToken}`
            return instance(originalRequest)
          }
        } catch {
          // Refresh failed, proceed to logout
        }
      }
      useAuthStore.getState().logout()
      window.location.href = '/login'
    }
    // Round 16: 错误消息优先级:FastAPI detail > body.message > body.data.message > 默认
    const detail = error.response?.data?.detail
    const detailMsg = Array.isArray(detail) ? detail.map((d: any) => d?.msg).filter(Boolean).join('; ') : detail
    // 增强网络错误判断：无响应、超时、连接拒绝、网络中断等
    const isNetworkErr = !error.response
      || error.code === 'ECONNABORTED'
      || error.code === 'ECONNREFUSED'
      || error.code === 'ENETUNREACH'
      || error.code === 'ERR_NETWORK'
      || error.message?.includes('Network Error')
      || error.message?.includes('timeout')
    const msg = detailMsg
      || error.response?.data?.message
      || (isNetworkErr ? '网络连接异常，请检查网络或后端服务是否启动' : null)
      || error.message
      || '请求失败'
    return Promise.reject(new Error(msg))
  },
)

const api = instance as ApiClient
export default api
