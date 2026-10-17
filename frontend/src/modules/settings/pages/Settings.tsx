import { useState, useEffect } from 'react'
import {
  Card,
  Form,
  Input,
  Button,
  Switch,
  Select,
  Space,
  Typography,
  Row,
  Col,
  Divider,
  message,
  Tabs,
  Avatar,
  Modal,
  QRCode,
} from 'antd'
import {
  UserOutlined,
  LockOutlined,
  BellOutlined,
  SettingOutlined,
  SaveOutlined,
  SafetyOutlined,
} from '@ant-design/icons'
import { useTranslation } from 'react-i18next'
import { authAPI, settingsAPI } from '../../../api'
import { useAuthStore } from '../../../stores/auth'
import { PageHeader } from '../../../components/common'
// R64: Reuse shared accessible password-strength indicator
import { PasswordStrength } from '../../../components/common'
import styles from './Settings.module.css'

const { Text } = Typography

function Settings() {
  const { t } = useTranslation()
  const [loading, setLoading] = useState(false)
  const [profileLoading, setProfileLoading] = useState(false)
  const [passwordLoading, setPasswordLoading] = useState(false)
  const [mfaModalVisible, setMfaModalVisible] = useState(false)
  const [mfaSetupData, setMfaSetupData] = useState<{ secret: string; provisioning_uri: string } | null>(null)
  // R64: Track new-password value to drive the inline strength indicator
  const [newPassword, setNewPassword] = useState('')
  const [form] = Form.useForm()
  const [passwordForm] = Form.useForm()
  const [mfaForm] = Form.useForm()
  const [notifForm] = Form.useForm()
  const [systemForm] = Form.useForm()
  const { user, setUser } = useAuthStore()
  const [_notifSettings, setNotifSettings] = useState({
    email_notifications: true,
    in_app_notifications: true,
    audit_task_assigned: true,
    audit_task_completed: true,
    evidence_created: true,
    report_generated: true,
    workpaper_reviewed: true,
    system_maintenance: false,
  })
  const [_systemSettings, setSystemSettings] = useState({
    theme: 'light',
    language: 'zh-CN',
    timezone: 'Asia/Shanghai',
    date_format: 'YYYY-MM-DD',
    page_size: 20,
    auto_save_draft: true,
    show_tutorial: true,
  })
  const [notifLoading, setNotifLoading] = useState(false)
  const [systemLoading, setSystemLoading] = useState(false)

  useEffect(() => {
    fetchCurrentUser()
    fetchNotificationSettings()
    fetchSystemSettings()
  }, [])

  const fetchNotificationSettings = async () => {
    try {
      const data = await settingsAPI.getNotificationSettings() as any
      const settings = {
        email_notifications: data?.email_notifications ?? true,
        in_app_notifications: data?.in_app_notifications ?? true,
        audit_task_assigned: data?.audit_task_assigned ?? true,
        audit_task_completed: data?.audit_task_completed ?? true,
        evidence_created: data?.evidence_created ?? true,
        report_generated: data?.report_generated ?? true,
        workpaper_reviewed: data?.workpaper_reviewed ?? true,
        system_maintenance: data?.system_maintenance ?? false,
      }
      setNotifSettings(settings)
      notifForm.setFieldsValue(settings)
    } catch {
      // silent - use defaults
    }
  }

  const fetchSystemSettings = async () => {
    try {
      const data = await settingsAPI.getSystemSettings() as any
      const settings = {
        theme: data?.theme || 'light',
        language: data?.language || 'zh-CN',
        timezone: data?.timezone || 'Asia/Shanghai',
        date_format: data?.date_format || 'YYYY-MM-DD',
        page_size: data?.page_size || 20,
        auto_save_draft: data?.auto_save_draft ?? true,
        show_tutorial: data?.show_tutorial ?? true,
      }
      setSystemSettings(settings)
      systemForm.setFieldsValue(settings)
    } catch {
      // silent - use defaults
    }
  }

  const handleSaveNotifications = async () => {
    setNotifLoading(true)
    try {
      const values = await notifForm.validateFields()
      await settingsAPI.updateNotificationSettings({
        email_notifications: values.email_notifications,
        in_app_notifications: values.in_app_notifications,
        audit_task_assigned: values.audit_task_assigned,
        audit_task_completed: values.audit_task_completed,
        evidence_created: values.evidence_created,
        report_generated: values.report_generated,
        workpaper_reviewed: values.workpaper_reviewed,
        system_maintenance: values.system_maintenance,
      })
      setNotifSettings(values)
      message.success('通知设置已保存')
    } catch (err: any) {
      if (err?.errorFields) return
      message.error(err?.message || '保存通知设置失败')
    } finally {
      setNotifLoading(false)
    }
  }

  const handleSaveSystemSettings = async () => {
    setSystemLoading(true)
    try {
      const values = await systemForm.validateFields()
      await settingsAPI.updateSystemSettings({
        theme: values.theme,
        language: values.language,
        timezone: values.timezone,
        date_format: values.date_format,
        page_size: Number(values.page_size),
        auto_save_draft: values.auto_save_draft,
        show_tutorial: values.show_tutorial,
      })
      setSystemSettings(values)
      message.success('系统设置已保存')
    } catch (err: any) {
      if (err?.errorFields) return
      message.error(err?.message || '保存系统设置失败')
    } finally {
      setSystemLoading(false)
    }
  }

  const fetchCurrentUser = async () => {
    setProfileLoading(true)
    try {
      const response = await authAPI.getCurrentUser()
      if (response) {
        setUser(response)
      }
    } catch {
      if (import.meta.env.DEV) {
        console.error('Failed to fetch current user')
      }
    } finally {
      setProfileLoading(false)
    }
  }

  const handleSaveProfile = async () => {
    try {
      const values = await form.validateFields()
      setLoading(true)
      await settingsAPI.updateProfile({
        email: values.email,
        full_name: values.display_name,
        phone: values.phone,
      })
      message.success(t('settings.profileUpdateSuccess'))
      await fetchCurrentUser()
    } catch (err: any) {
      // R65: Surface the actual backend message (already user-friendly via the
      // client interceptor) instead of a generic string. Form-validation
      // rejections (errorFields) are shown inline by antd and need no toast.
      if (err?.errorFields) return
      message.error(err?.message || t('settings.profileUpdateFailed'))
    } finally {
      setLoading(false)
    }
  }

  const handleChangePassword = async () => {
    try {
      const values = await passwordForm.validateFields()
      setPasswordLoading(true)
      await settingsAPI.changePassword(values.currentPassword, values.newPassword)
      message.success(t('settings.passwordChangeSuccess'))
      passwordForm.resetFields()
      setNewPassword('')
    } catch (err: any) {
      // R65: Show the real reason (e.g. "current password incorrect") rather
      // than a generic failure string. Form-validation rejections are inline.
      if (err?.errorFields) return
      message.error(err?.message || t('settings.passwordChangeFailed'))
    } finally {
      setPasswordLoading(false)
    }
  }

  const handleMFASetup = async () => {
    try {
      const response = await authAPI.setupMFA()
      if (response) {
        setMfaSetupData({
          secret: response.secret,
          // P1 修复: 原用 response.qr_code_url，而后端曾把 otpauth URI 拼进
          // 第三方二维码服务 URL 返回，导致二维码内容是一个 https 链接而非
          // otpauth://totp/... —— 标准验证器无法完成绑定(功能失效)，
          // 且该链接一旦被访问即等于把 2FA 共享密钥交给境外第三方。
          // 现直接使用 otpauth provisioning URI，由 antd QRCode 本地渲染。
          provisioning_uri: response.provisioning_uri ?? response.qr_code_url,
        })
        setMfaModalVisible(true)
      }
    } catch (err: any) {
      // R65: Surface backend message
      message.error(err?.message || t('settings.mfaSetupFailed'))
    }
  }

  const handleMFAVerify = async () => {
    try {
      const values = await mfaForm.validateFields()
      await authAPI.enableMFA(values.code)
      if (user) setUser({ ...user, mfa_enabled: true })
      message.success(t('settings.mfaEnabled'))
      setMfaModalVisible(false)
      mfaForm.resetFields()
    } catch (err: any) {
      if (err?.errorFields) return
      message.error(err?.message || t('settings.mfaVerifyFailed'))
    }
  }

  const handleMFADisable = async () => {
    try {
      const values = await passwordForm.validateFields(['currentPassword'])
      await authAPI.disableMFA(values.currentPassword)
      if (user) setUser({ ...user, mfa_enabled: false })
      message.success(t('settings.mfaDisabled'))
    } catch (err: any) {
      if (err?.errorFields) return
      message.error(err?.message || t('settings.mfaDisableFailed'))
    }
  }

  const tabItems = [
    {
      key: 'profile',
      label: (
        <span>
          <UserOutlined />
          {t('settings.profile')}
        </span>
      ),
      children: (
        <Card loading={profileLoading}>
          <Row gutter={24}>
            <Col span={8}>
              <div className={styles.avatarSection}>
                <Avatar size={120} icon={<UserOutlined />} />
                <Button>{t('settings.changeAvatar')}</Button>
              </div>
            </Col>
            <Col span={16}>
              <Form
                form={form}
                layout="vertical"
                initialValues={
                  user
                    ? {
                        username: user.username,
                        email: user.email,
                        display_name: user.full_name,
                        phone: user.phone,
                      }
                    : {}
                }
              >
                <Form.Item label={t('auth.username')} name="username">
                  <Input disabled />
                </Form.Item>
                <Form.Item label={t('settings.displayName')} name="display_name">
                  <Input placeholder={t('settings.displayNamePlaceholder')} />
                </Form.Item>
                <Form.Item label={t('settings.email')} name="email">
                  <Input placeholder={t('settings.emailPlaceholder')} />
                </Form.Item>
                <Form.Item label={t('settings.phone')} name="phone">
                  <Input placeholder={t('settings.phonePlaceholder')} />
                </Form.Item>
              </Form>
            </Col>
          </Row>
        </Card>
      ),
    },
    {
      key: 'security',
      label: (
        <span>
          <LockOutlined />
          {t('settings.security')}
        </span>
      ),
      children: (
        <Card>
          <Typography.Title level={5}>{t('settings.changePassword')}</Typography.Title>
          <Form form={passwordForm} layout="vertical" className={styles.narrowForm}>
            <Form.Item
              label={t('settings.currentPassword')}
              name="currentPassword"
              rules={[{ required: true, message: t('settings.currentPasswordRequired') }]}
            >
              <Input.Password placeholder={t('settings.currentPasswordPlaceholder')} />
            </Form.Item>
            <Form.Item
              label={t('settings.newPassword')}
              name="newPassword"
              rules={[
                { required: true, message: t('settings.newPasswordRequired') },
                // R66: Match backend minimum (8 chars); was 6.
                { min: 8, message: t('settings.newPasswordMin') },
              ]}
            >
              <Input.Password
                placeholder={t('settings.newPasswordPlaceholder')}
                onChange={(e) => setNewPassword(e.target.value)}
              />
            </Form.Item>
            {/* R66: Inline password-strength indicator (aria-live) as the user types */}
            <div style={{ marginTop: -8, marginBottom: 16 }}>
              <PasswordStrength password={newPassword} />
            </div>
            <Form.Item
              label={t('settings.confirmPassword')}
              name="confirmPassword"
              rules={[
                { required: true, message: t('settings.confirmPasswordRequired') },
                // R66: Inline cross-field validation so mismatch shows on the
                // field itself, not only as a toast after submit.
                ({ getFieldValue }) => ({
                  validator(_, value) {
                    if (!value || getFieldValue('newPassword') === value) {
                      return Promise.resolve()
                    }
                    return Promise.reject(new Error(t('settings.passwordMismatch')))
                  },
                }),
              ]}
            >
              <Input.Password placeholder={t('settings.confirmPasswordPlaceholder')} />
            </Form.Item>
            <Button type="primary" onClick={handleChangePassword} loading={passwordLoading}>
              {t('settings.changePassword')}
            </Button>
          </Form>

          <Divider />

          <Typography.Title level={5}>{t('settings.mfa')}</Typography.Title>
          <Space direction="vertical" size="middle">
            {user?.mfa_enabled ? (
              <>
                <Space>
                  <SafetyOutlined style={{ color: '#52c41a', fontSize: 20 }} />
                  <Text strong>{t('settings.mfaEnabled')}</Text>
                </Space>
                <Button danger onClick={handleMFADisable}>
                  {t('settings.mfaDisable')}
                </Button>
              </>
            ) : (
              <>
                <Text type="secondary">{t('settings.mfaEnable')}</Text>
                <Button type="primary" icon={<SafetyOutlined />} onClick={handleMFASetup}>
                  {t('settings.mfaSetup')}
                </Button>
              </>
            )}
          </Space>

          <Divider />

          <Typography.Title level={5}>{t('settings.loginLog')}</Typography.Title>
          <Text type="secondary">
            {t('settings.lastLogin')}:{' '}
            {user?.last_login ? new Date(user.last_login).toLocaleString() : t('settings.noLoginRecord')}
          </Text>
        </Card>
      ),
    },
    {
      key: 'notification',
      label: (
        <span>
          <BellOutlined />
          {t('settings.notification')}
        </span>
      ),
      children: (
        <Card
          extra={
            <Button type="primary" icon={<SaveOutlined />} loading={notifLoading} onClick={handleSaveNotifications}>
              {t('settings.saveSettings')}
            </Button>
          }
        >
          <Typography.Title level={5}>{t('settings.messageNotification')}</Typography.Title>
          <Form form={notifForm} layout="vertical" className={styles.narrowForm}>
            <div className={styles.settingRow}>
              <div>
                <Text strong>站内通知</Text>
                <br />
                <Text type="secondary">浏览器/应用内消息通知</Text>
              </div>
              <Form.Item name="in_app_notifications" valuePropName="checked" noStyle>
                <Switch />
              </Form.Item>
            </div>
            <div className={styles.settingRow}>
              <div>
                <Text strong>{t('settings.emailNotification')}</Text>
                <br />
                <Text type="secondary">{t('settings.emailNotificationDesc')}</Text>
              </div>
              <Form.Item name="email_notifications" valuePropName="checked" noStyle>
                <Switch />
              </Form.Item>
            </div>
            <Divider />
            <Typography.Title level={5}>审计事件通知</Typography.Title>
            <div className={styles.settingRow}>
              <div>
                <Text strong>审计任务分配</Text>
                <br />
                <Text type="secondary">收到新审计任务分配时通知</Text>
              </div>
              <Form.Item name="audit_task_assigned" valuePropName="checked" noStyle>
                <Switch />
              </Form.Item>
            </div>
            <div className={styles.settingRow}>
              <div>
                <Text strong>审计任务完成</Text>
                <br />
                <Text type="secondary">审计任务完成时通知</Text>
              </div>
              <Form.Item name="audit_task_completed" valuePropName="checked" noStyle>
                <Switch />
              </Form.Item>
            </div>
            <div className={styles.settingRow}>
              <div>
                <Text strong>证据创建</Text>
                <br />
                <Text type="secondary">新审计证据创建时通知</Text>
              </div>
              <Form.Item name="evidence_created" valuePropName="checked" noStyle>
                <Switch />
              </Form.Item>
            </div>
            <div className={styles.settingRow}>
              <div>
                <Text strong>报告生成</Text>
                <br />
                <Text type="secondary">审计报告生成完成时通知</Text>
              </div>
              <Form.Item name="report_generated" valuePropName="checked" noStyle>
                <Switch />
              </Form.Item>
            </div>
            <div className={styles.settingRow}>
              <div>
                <Text strong>工作底稿审核</Text>
                <br />
                <Text type="secondary">工作底稿审核状态变更时通知</Text>
              </div>
              <Form.Item name="workpaper_reviewed" valuePropName="checked" noStyle>
                <Switch />
              </Form.Item>
            </div>
            <div className={styles.settingRow}>
              <div>
                <Text strong>系统维护</Text>
                <br />
                <Text type="secondary">系统维护和升级公告通知</Text>
              </div>
              <Form.Item name="system_maintenance" valuePropName="checked" noStyle>
                <Switch />
              </Form.Item>
            </div>
          </Form>
        </Card>
      ),
    },
    {
      key: 'system',
      label: (
        <span>
          <SettingOutlined />
          {t('settings.system')}
        </span>
      ),
      children: (
        <Card
          extra={
            <Button type="primary" icon={<SaveOutlined />} loading={systemLoading} onClick={handleSaveSystemSettings}>
              {t('settings.saveSettings')}
            </Button>
          }
        >
          <Typography.Title level={5}>{t('settings.generalSettings')}</Typography.Title>
          <Form form={systemForm} layout="vertical" className={styles.narrowForm}>
            <Form.Item label="主题" name="theme">
              <Select>
                <Select.Option value="light">浅色模式</Select.Option>
                <Select.Option value="dark">深色模式</Select.Option>
                <Select.Option value="auto">跟随系统</Select.Option>
              </Select>
            </Form.Item>
            <Form.Item label="语言" name="language">
              <Select>
                <Select.Option value="zh-CN">简体中文</Select.Option>
                <Select.Option value="en-US">English</Select.Option>
              </Select>
            </Form.Item>
            <Form.Item label="时区" name="timezone">
              <Select>
                <Select.Option value="Asia/Shanghai">Asia/Shanghai (UTC+8)</Select.Option>
                <Select.Option value="UTC">UTC</Select.Option>
              </Select>
            </Form.Item>
            <Form.Item label="日期格式" name="date_format">
              <Select>
                <Select.Option value="YYYY-MM-DD">YYYY-MM-DD</Select.Option>
                <Select.Option value="YYYY/MM/DD">YYYY/MM/DD</Select.Option>
                <Select.Option value="DD/MM/YYYY">DD/MM/YYYY</Select.Option>
              </Select>
            </Form.Item>
            <Form.Item label="默认分页大小" name="page_size">
              <Input type="number" min={5} max={100} />
            </Form.Item>
            <div className={styles.settingRow}>
              <div>
                <Text strong>自动保存草稿</Text>
                <br />
                <Text type="secondary">编辑时自动保存工作底稿草稿</Text>
              </div>
              <Form.Item name="auto_save_draft" valuePropName="checked" noStyle>
                <Switch />
              </Form.Item>
            </div>
            <div className={styles.settingRow}>
              <div>
                <Text strong>显示教程提示</Text>
                <br />
                <Text type="secondary">在界面上显示新手指引和操作提示</Text>
              </div>
              <Form.Item name="show_tutorial" valuePropName="checked" noStyle>
                <Switch />
              </Form.Item>
            </div>
          </Form>
        </Card>
      ),
    },
  ]

  return (
    <div className={styles.container}>
      <PageHeader
        title={t('settings.title')}
        subtitle={t('settings.subtitle')}
      />

      <Tabs
        tabPosition="left"
        items={tabItems}
        className={styles.settingsTabs}
      />

      <div className={styles.saveBar}>
        <Button
          type="primary"
          icon={<SaveOutlined />}
          size="large"
          loading={loading}
          onClick={handleSaveProfile}
        >
          {t('settings.saveSettings')}
        </Button>
      </div>

      <Modal
        title={t('settings.mfaSetup')}
        open={mfaModalVisible}
        onCancel={() => setMfaModalVisible(false)}
        footer={null}
      >
        <Space direction="vertical" style={{ width: '100%' }} align="center">
          <Typography.Title level={5}>
            {t('settings.mfaScanQR')}
          </Typography.Title>
          {mfaSetupData?.provisioning_uri && (
            <QRCode value={mfaSetupData.provisioning_uri} size={200} />
          )}
          <Text type="secondary">{t('settings.mfaSecret')}: {mfaSetupData?.secret}</Text>
          <Divider />
          <Form form={mfaForm} layout="vertical" style={{ width: '100%' }}>
            <Form.Item
              label={t('settings.mfaCodeLabel')}
              name="code"
              rules={[{ required: true, message: t('settings.mfaCodeRequired') }]}
            >
              <Input.OTP length={6} />
            </Form.Item>
            <Button type="primary" block onClick={handleMFAVerify}>
              {t('settings.mfaVerifyAndEnable')}
            </Button>
          </Form>
        </Space>
      </Modal>
    </div>
  )
}

export default Settings
