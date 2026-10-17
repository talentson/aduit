import { useState } from 'react'
import { Form, Input, Button, Card, message } from 'antd'
import { UserOutlined, LockOutlined, MailOutlined, SafetyCertificateOutlined } from '@ant-design/icons'
import { useNavigate, Link } from 'react-router-dom'
import { useAuthStore } from '../../../stores/auth'
import { authAPI } from '../../../api'
import { useTranslation } from 'react-i18next'
import { PasswordStrength } from '../../../components/common'
import styles from './Login.module.css'

interface RegisterForm {
  username: string
  email: string
  password: string
  confirmPassword: string
}

export default function Register() {
  const { t } = useTranslation()
  const [loading, setLoading] = useState(false)
  const [password, setPassword] = useState('')
  const navigate = useNavigate()
  const { login } = useAuthStore()
  const [form] = Form.useForm<RegisterForm>()

  const handleSubmit = async (values: RegisterForm) => {
    if (values.password !== values.confirmPassword) {
      message.error(t('auth.passwordMismatch'))
      return
    }

    setLoading(true)
    try {
      const data = await authAPI.register({
        username: values.username,
        email: values.email,
        password: values.password,
      }) as any
      login(data.access_token, data.refresh_token, data.user)
      message.success(t('auth.registerSuccess'))
      navigate('/dashboard', { replace: true })
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : t('auth.registerFailed')
      message.error(msg)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className={styles.container}>
      <Card className={styles.card} variant="borderless">
        <div className={styles.title}>
          <SafetyCertificateOutlined className={styles.titleIcon} />
          <span>{t('auth.registerTitle')}</span>
        </div>
        <Form
          form={form}
          onFinish={handleSubmit}
          size="large"
        >
          <Form.Item
            name="username"
            rules={[
              { required: true, message: t('auth.usernameRequired') },
              { pattern: /^[a-zA-Z0-9_]+$/, message: t('auth.usernameFormat') },
              { min: 3, max: 50, message: t('auth.usernameLength') },
            ]}
          >
            <Input prefix={<UserOutlined />} placeholder={t('auth.username')} />
          </Form.Item>
          <Form.Item
            name="email"
            rules={[
              { required: true, message: t('auth.emailRequired') },
              { type: 'email', message: t('auth.emailInvalid') },
            ]}
          >
            <Input prefix={<MailOutlined />} placeholder={t('auth.emailPlaceholder')} />
          </Form.Item>
          <Form.Item
            name="password"
            rules={[
              { required: true, message: t('auth.passwordRequired') },
              // R63: Match backend minimum (8 chars) noted in Login; was 6.
              { min: 8, message: t('auth.passwordLength') },
            ]}
          >
            <Input.Password
              prefix={<LockOutlined />}
              placeholder={t('auth.passwordPlaceholder')}
              onChange={(e) => setPassword(e.target.value)}
            />
          </Form.Item>
          {/* R63: Show password strength inline as the user types (not only on submit) */}
          <div className={styles.strengthBar}>
            <PasswordStrength password={password} />
          </div>
          <Form.Item
            name="confirmPassword"
            rules={[
              { required: true, message: t('auth.passwordConfirmRequired') },
              ({ getFieldValue }) => ({
                validator(_, value) {
                  if (!value || getFieldValue('password') === value) {
                    return Promise.resolve()
                  }
                  return Promise.reject(new Error(t('auth.passwordMismatch')))
                },
              }),
            ]}
          >
            <Input.Password prefix={<LockOutlined />} placeholder={t('auth.passwordConfirmPlaceholder')} />
          </Form.Item>
          <Form.Item>
            <Button type="primary" htmlType="submit" loading={loading} block>
              {t('auth.registerButton')}
            </Button>
          </Form.Item>
          <Form.Item>
            <div style={{ textAlign: 'center' }}>
              {t('auth.alreadyHaveAccount')}<Link to="/login">{t('auth.loginNow')}</Link>
            </div>
          </Form.Item>
        </Form>
      </Card>
    </div>
  )
}
