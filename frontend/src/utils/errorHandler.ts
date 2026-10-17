import axios from 'axios'
import { message } from 'antd'

export enum AuditErrorCode {
  NETWORK_ERROR = 'NETWORK_ERROR',
  TIMEOUT = 'TIMEOUT',
  UNAUTHORIZED = 'UNAUTHORIZED',
  FORBIDDEN = 'FORBIDDEN',
  NOT_FOUND = 'NOT_FOUND',
  VALIDATION_ERROR = 'VALIDATION_ERROR',
  SERVER_ERROR = 'SERVER_ERROR',
  SERVICE_UNAVAILABLE = 'SERVICE_UNAVAILABLE',
  BUSINESS_ERROR = 'BUSINESS_ERROR',
  UNKNOWN = 'UNKNOWN',
}

export class AuditError extends Error {
  code: AuditErrorCode
  status?: number
  details?: unknown

  constructor(
    code: AuditErrorCode,
    message: string,
    status?: number,
    details?: unknown
  ) {
    super(message)
    this.name = 'AuditError'
    this.code = code
    this.status = status
    this.details = details
  }
}

export function parseError(error: unknown): AuditError {
  if (error instanceof AuditError) {
    return error
  }

  if (axios.isAxiosError(error)) {
    const status = error.response?.status
    const data = error.response?.data

    if (error.code === 'ECONNABORTED') {
      return new AuditError(
        AuditErrorCode.TIMEOUT,
        '请求超时，请稍后重试',
        408
      )
    }
    if (!error.response) {
      return new AuditError(
        AuditErrorCode.NETWORK_ERROR,
        '网络连接失败，请检查网络',
        0
      )
    }

    switch (status) {
      case 401:
        return new AuditError(
          AuditErrorCode.UNAUTHORIZED,
          '登录已过期，请重新登录',
          status,
          data
        )
      case 403:
        return new AuditError(
          AuditErrorCode.FORBIDDEN,
          '权限不足，无法执行此操作',
          status,
          data
        )
      case 404:
        return new AuditError(
          AuditErrorCode.NOT_FOUND,
          '请求的资源不存在',
          status,
          data
        )
      case 422: {
        const validationErrors = data?.detail
        let msg = '输入数据有误，请检查后重试'
        if (Array.isArray(validationErrors) && validationErrors[0]?.msg) {
          msg = `验证失败: ${validationErrors[0].msg}`
        }
        return new AuditError(
          AuditErrorCode.VALIDATION_ERROR,
          msg,
          status,
          validationErrors
        )
      }
      case 500:
        return new AuditError(
          AuditErrorCode.SERVER_ERROR,
          '服务器内部错误，请联系管理员',
          status,
          data
        )
      case 503:
        return new AuditError(
          AuditErrorCode.SERVICE_UNAVAILABLE,
          '服务暂时不可用，请稍后重试',
          status,
          data
        )
      default:
        return new AuditError(
          AuditErrorCode.BUSINESS_ERROR,
          data?.message || '操作失败，请稍后重试',
          status,
          data
        )
    }
  }

  if (error instanceof Error) {
    return new AuditError(
      AuditErrorCode.UNKNOWN,
      error.message || '发生未知错误',
      undefined,
      error
    )
  }

  return new AuditError(
    AuditErrorCode.UNKNOWN,
    '发生未知错误',
    undefined,
    error
  )
}

export function handleError(
  error: unknown,
  shouldShowMessage = true
): AuditError {
  const auditError = parseError(error)

  if (import.meta.env.DEV) {
    console.error('[AuditError]', auditError.code, auditError.message, auditError.details)
  }

  if (shouldShowMessage) {
    message.error(auditError.message)
  }

  if (auditError.code === AuditErrorCode.UNAUTHORIZED) {
    // setTimeout(() => window.location.href = '/login', 1500)
  }

  return auditError
}

export function isRetryableError(error: unknown): boolean {
  if (axios.isAxiosError(error)) {
    if (!error.response) {
      return true
    }
    if (error.code === 'ECONNABORTED') {
      return true
    }
    const status = error.response.status
    if (status === 429 || (status >= 500 && status <= 599)) {
      return true
    }
    return false
  }

  if (error instanceof AuditError) {
    const retryableCodes = [
      AuditErrorCode.NETWORK_ERROR,
      AuditErrorCode.TIMEOUT,
      AuditErrorCode.SERVER_ERROR,
      AuditErrorCode.SERVICE_UNAVAILABLE,
    ]
    return retryableCodes.includes(error.code)
  }

  if (error instanceof Error) {
    return false
  }

  return false
}

export async function safeExecute<T>(
  asyncFn: () => Promise<T>
): Promise<{ data: T | null; error: AuditError | null }> {
  try {
    const data = await asyncFn()
    return { data, error: null }
  } catch (error) {
    const auditError = handleError(error)
    return { data: null, error: auditError }
  }
}
