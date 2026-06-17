/**
 * 表单验证 - Round 63
 *
 * 涵盖:
 *  - 内置规则(必填、长度、邮箱、手机号、URL、密码强度)
 *  - 自定义验证器
 *  - 错误信息国际化
 */

export type ValidationRule = {
  required?: boolean
  minLength?: number
  maxLength?: number
  pattern?: RegExp
  email?: boolean
  phone?: boolean
  url?: boolean
  custom?: (value: unknown) => string | null
  message?: string
}

export type FieldSchema = {
  [field: string]: ValidationRule | ValidationRule[]
}

export type ValidationErrors = Record<string, string>

const EMAIL_RE = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/
const PHONE_RE = /^1[3-9]\d{9}$/
const URL_RE = /^https?:\/\/[^\s]+$/

export function validateField(value: unknown, rule: ValidationRule): string | null {
  const isEmpty = value === null || value === undefined || value === ''

  if (rule.required && isEmpty) {
    return rule.message || '此字段为必填项'
  }
  if (isEmpty) return null

  const v = String(value)

  if (rule.minLength !== undefined && v.length < rule.minLength) {
    return rule.message || `长度不能少于 ${rule.minLength} 个字符`
  }
  if (rule.maxLength !== undefined && v.length > rule.maxLength) {
    return rule.message || `长度不能超过 ${rule.maxLength} 个字符`
  }
  if (rule.pattern && !rule.pattern.test(v)) {
    return rule.message || '格式不正确'
  }
  if (rule.email && !EMAIL_RE.test(v)) {
    return rule.message || '请输入有效的邮箱地址'
  }
  if (rule.phone && !PHONE_RE.test(v)) {
    return rule.message || '请输入有效的手机号'
  }
  if (rule.url && !URL_RE.test(v)) {
    return rule.message || '请输入有效的 URL'
  }
  if (rule.custom) {
    return rule.custom(value)
  }
  return null
}

export function validate<T extends Record<string, unknown>>(
  data: T,
  schema: FieldSchema
): ValidationErrors {
  const errors: ValidationErrors = {}
  for (const [field, ruleOrRules] of Object.entries(schema)) {
    const rules = Array.isArray(ruleOrRules) ? ruleOrRules : [ruleOrRules]
    for (const rule of rules) {
      const err = validateField(data[field], rule)
      if (err) {
        errors[field] = err
        break
      }
    }
  }
  return errors
}

export function isValid(errors: ValidationErrors): boolean {
  return Object.keys(errors).length === 0
}

/**
 * 密码强度计算
 * @returns 0-4: 弱/较弱/中等/较强/强
 */
export function passwordStrength(password: string): {
  score: 0 | 1 | 2 | 3 | 4
  label: string
  suggestions: string[]
} {
  if (!password) {
    return { score: 0, label: '请输入密码', suggestions: [] }
  }
  let score = 0
  const suggestions: string[] = []
  if (password.length >= 8) score++
  else suggestions.push('密码至少 8 位')
  if (/[a-z]/.test(password) && /[A-Z]/.test(password)) score++
  else suggestions.push('包含大小写字母')
  if (/\d/.test(password)) score++
  else suggestions.push('包含数字')
  if (/[^A-Za-z0-9]/.test(password)) score++
  else suggestions.push('包含特殊字符')
  // 减分
  if (/^(\d+|[a-z]+|[A-Z]+)$/.test(password) && password.length < 12) {
    score = Math.max(0, score - 1)
  }

  const labels = ['弱', '较弱', '中等', '较强', '强']
  const safeScore = Math.min(4, Math.max(0, score))
  return {
    score: safeScore as 0 | 1 | 2 | 3 | 4,
    label: labels[safeScore] ?? '弱',
    suggestions,
  }
}
