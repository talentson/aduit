import { useState, useCallback, useEffect } from 'react'
import { Form, Input, Button, Card, message, Progress, Checkbox } from 'antd'
import { UserOutlined, LockOutlined, SafetyCertificateOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useAuthStore } from '../../../stores/auth'
import { authAPI } from '../../../api'
import styles from './Login.module.css'

interface LoginForm {
  username: string
  password: string
  remember: boolean
}

const MAX_LOGIN_ATTEMPTS = 5
const LOCKOUT_DURATION = 5 * 60 * 1000

// 密码强度评估：与后端规则一致（8位+大写+小写+数字+特殊字符）
function getPasswordStrength(password: string, t: (key: string) => string): { score: number; label: string; color: string } {
  if (!password) return { score: 0, label: '', color: '' }
  let score = 0
  // 长度规则：后端要求至少8位
  if (password.length >= 8) score += 1
  if (password.length >= 12) score += 1
  // 字符类型规则：后端要求大写+小写+数字+特殊字符
  if (/[A-Z]/.test(password)) score += 1
  if (/[a-z]/.test(password)) score += 1
  if (/[0-9]/.test(password)) score += 1
  if (/[^A-Za-z0-9]/.test(password)) score += 1

  if (score <= 2) return { score: 25, label: t('auth.passwordStrengthWeak'), color: '#ff4d4f' }
  if (score <= 4) return { score: 50, label: t('auth.passwordStrengthMedium'), color: '#faad14' }
  return { score: 100, label: t('auth.passwordStrengthStrong'), color: '#52c41a' }
}

function getLockoutInfo(): { locked: boolean; remainingMs: number } {
  const lockedUntil = localStorage.getItem('audit-login-locked-until')
  if (!lockedUntil) return { locked: false, remainingMs: 0 }
  const remaining = parseInt(lockedUntil, 10) - Date.now()
  if (remaining <= 0) {
    localStorage.removeItem('audit-login-locked-until')
    localStorage.removeItem('audit-login-attempts')
    return { locked: false, remainingMs: 0 }
  }
  return { locked: true, remainingMs: remaining }
}

export default function Login() {
  const [loading, setLoading] = useState(false)
  const [loginAttempts, setLoginAttempts] = useState(() =>
    parseInt(localStorage.getItem('audit-login-attempts') || '0', 10)
  )
  const [locked, setLocked] = useState(() => getLockoutInfo().locked)
  const [lockCountdown, setLockCountdown] = useState(() => {
    const info = getLockoutInfo()
    return info.locked ? Math.ceil(info.remainingMs / 1000) : 0
  })
  const [password, setPassword] = useState('')
  const [rememberUsername, setRememberUsername] = useState(() =>
    !!localStorage.getItem('audit-remembered-username')
  )

  const navigate = useNavigate()
  const { login } = useAuthStore()
  const { t } = useTranslation()
  const [form] = Form.useForm<LoginForm>()

  useEffect(() => {
    if (rememberUsername) {
      const saved = localStorage.getItem('audit-remembered-username')
      if (saved) {
        form.setFieldValue('username', saved)
        form.setFieldValue('remember', true)
      }
    }
  }, [form, rememberUsername])

  useEffect(() => {
    if (!locked) return
    const timer = setInterval(() => {
      const info = getLockoutInfo()
      if (!info.locked) {
        setLocked(false)
        setLockCountdown(0)
        setLoginAttempts(0)
        clearInterval(timer)
      } else {
        setLockCountdown(Math.ceil(info.remainingMs / 1000))
      }
    }, 1000)
    return () => clearInterval(timer)
  }, [locked])

  const handleLoginFailure = useCallback(() => {
    const nextAttempts = loginAttempts + 1
    setLoginAttempts(nextAttempts)
    localStorage.setItem('audit-login-attempts', String(nextAttempts))

    if (nextAttempts >= MAX_LOGIN_ATTEMPTS) {
      const lockedUntil = Date.now() + LOCKOUT_DURATION
      localStorage.setItem('audit-login-locked-until', String(lockedUntil))
      setLocked(true)
      setLockCountdown(Math.ceil(LOCKOUT_DURATION / 1000))
      message.error(`${t('auth.loginFailedTooManyPrefix')}${Math.ceil(LOCKOUT_DURATION / 60000)}${t('auth.minutesLaterRetry')}`)
    } else {
      message.error(`${t('auth.wrongCredentialsPrefix')}${MAX_LOGIN_ATTEMPTS - nextAttempts}${t('auth.chancesLeftSuffix')}`)
    }
  }, [loginAttempts, t])

  const handleSubmit = async (values: LoginForm) => {
    if (locked) {
      message.warning(`${t('auth.accountLockedPrefix')}${lockCountdown}${t('auth.secondsLaterRetry')}`)
      return
    }

    setLoading(true)
    try {
      const response = await authAPI.login({ username: values.username, password: values.password })
      const user = response.user
      const token = response.access_token
      login(token, response.refresh_token, user)

      if (values.remember) {
        localStorage.setItem('audit-remembered-username', values.username)
      } else {
        localStorage.removeItem('audit-remembered-username')
      }

      localStorage.removeItem('audit-login-attempts')
      localStorage.removeItem('audit-login-locked-until')
      setLoginAttempts(0)

      message.success(t('auth.loginSuccess'))
      // 使用 replace 防止回退到登录页，确保跳转到仪表盘
      navigate('/dashboard', { replace: true })
    } catch (err: any) {
      // 增强错误处理：区分网络错误/认证错误/锁定/服务端错误
      const errMsg = err?.message || t('auth.unknownError')
      const errCode = err?.code
      if (
        errMsg.includes('Network Error') ||
        errMsg.includes('timeout') ||
        errMsg.includes('ECONNREFUSED') ||
        errMsg.includes('网络连接异常')
      ) {
        message.error(t('auth.networkError'))
      } else if (
        errMsg.includes('401') ||
        errMsg.includes('用户名或密码错误') ||
        errMsg.includes('Invalid credentials') ||
        errMsg.includes('认证失败')
      ) {
        handleLoginFailure()
      } else if (errMsg.includes('403') || errMsg.includes('禁用') || errMsg.includes('disabled')) {
        message.error(t('auth.accountDisabled'))
      } else if (errMsg.includes('429') || errMsg.includes('过多') || errMsg.includes('too many')) {
        message.error(t('auth.tooManyRequests'))
      } else if (errCode === 401 || errCode === '401') {
        handleLoginFailure()
      } else if (errCode === 403 || errCode === '403') {
        message.error(t('auth.accountDisabled'))
      } else if (errCode === 429 || errCode === '429') {
        message.error(t('auth.tooManyRequests'))
      } else {
        message.error(`${t('auth.loginFailedPrefix')}${errMsg}`)
      }
    } finally {
      setLoading(false)
    }
  }

  const strength = getPasswordStrength(password, t)

  return (
    <div className={styles.container}>
      <Card className={styles.card} variant="borderless">
        <div className={styles.title}>
          <SafetyCertificateOutlined className={styles.titleIcon} />
          <span>{t('auth.systemTitle')}</span>
        </div>
        <Form
          form={form}
          onFinish={handleSubmit}
          size="large"
          initialValues={{ remember: rememberUsername }}
        >
          <Form.Item name="username" rules={[{ required: true, message: t('auth.usernameRequired') }]}>
            <Input prefix={<UserOutlined />} placeholder={t('auth.username')} disabled={locked} />
          </Form.Item>
          <Form.Item name="password" rules={[{ required: true, message: t('auth.passwordRequired') }]}>
            <Input.Password
              prefix={<LockOutlined />}
              placeholder={t('auth.password')}
              disabled={locked}
              onChange={(e) => setPassword(e.target.value)}
            />
          </Form.Item>
          {password && (
            <div className={styles.strengthBar}>
              <Progress
                percent={strength.score}
                showInfo={false}
                strokeColor={strength.color}
                size="small"
              />
              <span className={styles.strengthLabel} style={{ color: strength.color }}>
                {t('auth.passwordStrength')}：{strength.label}
              </span>
            </div>
          )}
          <Form.Item name="remember" valuePropName="checked">
            <Checkbox
              onChange={(e) => setRememberUsername(e.target.checked)}
            >
              {t('auth.rememberUsername')}
            </Checkbox>
          </Form.Item>
          <Form.Item>
            <Button
              type="primary"
              htmlType="submit"
              loading={loading}
              disabled={locked}
              block
            >
              {locked ? `${t('auth.lockedButtonPrefix')}${lockCountdown}${t('auth.lockedButtonSuffix')}` : t('auth.loginButton')}
            </Button>
          </Form.Item>
          {loginAttempts > 0 && !locked && (
            <div className={styles.attemptHint}>
              {t('auth.attemptsHintPrefix')}{loginAttempts}/{MAX_LOGIN_ATTEMPTS} {t('auth.attemptsHintSuffix')}
            </div>
          )}
        </Form>
      </Card>
    </div>
  )
}
