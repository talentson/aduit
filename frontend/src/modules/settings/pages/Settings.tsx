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
import { authAPI, settingsAPI } from '../../../api'
import { useAuthStore } from '../../../stores/auth'
import { PageHeader } from '../../../components/common'
import styles from './Settings.module.css'

const { Text } = Typography

function Settings() {
  const [loading, setLoading] = useState(false)
  const [profileLoading, setProfileLoading] = useState(false)
  const [passwordLoading, setPasswordLoading] = useState(false)
  const [mfaModalVisible, setMfaModalVisible] = useState(false)
  const [mfaSetupData, setMfaSetupData] = useState<{ secret: string; qr_code_url: string } | null>(null)
  const [form] = Form.useForm()
  const [passwordForm] = Form.useForm()
  const [mfaForm] = Form.useForm()
  const { user, setUser } = useAuthStore()

  useEffect(() => {
    fetchCurrentUser()
  }, [])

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
      message.success('个人资料更新成功')
      await fetchCurrentUser()
    } catch {
      message.error('保存失败，请检查输入内容')
    } finally {
      setLoading(false)
    }
  }

  const handleChangePassword = async () => {
    try {
      const values = await passwordForm.validateFields()
      if (values.newPassword !== values.confirmPassword) {
        message.error('两次输入的密码不一致')
        return
      }
      setPasswordLoading(true)
      await settingsAPI.changePassword(values.currentPassword, values.newPassword)
      message.success('密码修改成功')
      passwordForm.resetFields()
    } catch {
      message.error('密码修改失败，请检查当前密码是否正确')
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
          qr_code_url: response.qr_code_url,
        })
        setMfaModalVisible(true)
      }
    } catch {
      message.error('MFA设置失败')
    }
  }

  const handleMFAVerify = async () => {
    try {
      const values = await mfaForm.validateFields()
      await authAPI.enableMFA(values.token)
      message.success('双因素认证已启用')
      setMfaModalVisible(false)
      mfaForm.resetFields()
    } catch {
      message.error('验证失败，请检查验证码是否正确')
    }
  }

  const handleMFADisable = async () => {
    try {
      const values = await passwordForm.validateFields(['currentPassword'])
      await authAPI.disableMFA(values.currentPassword)
      message.success('双因素认证已禁用')
    } catch {
      message.error('禁用失败')
    }
  }

  const tabItems = [
    {
      key: 'profile',
      label: (
        <span>
          <UserOutlined />
          个人资料
        </span>
      ),
      children: (
        <Card loading={profileLoading}>
          <Row gutter={24}>
            <Col span={8}>
              <div className={styles.avatarSection}>
                <Avatar size={120} icon={<UserOutlined />} />
                <Button>更换头像</Button>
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
                <Form.Item label="用户名" name="username">
                  <Input disabled />
                </Form.Item>
                <Form.Item label="姓名" name="display_name">
                  <Input placeholder="请输入姓名" />
                </Form.Item>
                <Form.Item label="邮箱" name="email">
                  <Input placeholder="请输入邮箱" />
                </Form.Item>
                <Form.Item label="手机" name="phone">
                  <Input placeholder="请输入手机号" />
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
          安全设置
        </span>
      ),
      children: (
        <Card>
          <Typography.Title level={5}>修改密码</Typography.Title>
          <Form form={passwordForm} layout="vertical" className={styles.narrowForm}>
            <Form.Item
              label="当前密码"
              name="currentPassword"
              rules={[{ required: true, message: '请输入当前密码' }]}
            >
              <Input.Password placeholder="请输入当前密码" />
            </Form.Item>
            <Form.Item
              label="新密码"
              name="newPassword"
              rules={[
                { required: true, message: '请输入新密码' },
                { min: 6, message: '密码至少6位' },
              ]}
            >
              <Input.Password placeholder="请输入新密码" />
            </Form.Item>
            <Form.Item
              label="确认新密码"
              name="confirmPassword"
              rules={[{ required: true, message: '请再次输入新密码' }]}
            >
              <Input.Password placeholder="请再次输入新密码" />
            </Form.Item>
            <Button type="primary" onClick={handleChangePassword} loading={passwordLoading}>
              修改密码
            </Button>
          </Form>

          <Divider />

          <Typography.Title level={5}>双因素认证</Typography.Title>
          <Space direction="vertical" size="middle">
            {user?.mfa_enabled ? (
              <>
                <Space>
                  <SafetyOutlined style={{ color: '#52c41a', fontSize: 20 }} />
                  <Text strong>双因素认证已启用</Text>
                </Space>
                <Button danger onClick={handleMFADisable}>
                  禁用双因素认证
                </Button>
              </>
            ) : (
              <>
                <Text type="secondary">启用双因素认证增强账户安全</Text>
                <Button type="primary" icon={<SafetyOutlined />} onClick={handleMFASetup}>
                  设置双因素认证
                </Button>
              </>
            )}
          </Space>

          <Divider />

          <Typography.Title level={5}>登录日志</Typography.Title>
          <Text type="secondary">
            最近登录:{' '}
            {user?.last_login ? new Date(user.last_login).toLocaleString() : '暂无记录'}
          </Text>
        </Card>
      ),
    },
    {
      key: 'notification',
      label: (
        <span>
          <BellOutlined />
          通知设置
        </span>
      ),
      children: (
        <Card>
          <Typography.Title level={5}>消息通知</Typography.Title>
          <Space direction="vertical" style={{ width: '100%' }} size="middle">
            <div className={styles.settingRow}>
              <div>
                <Text strong>审计问题提醒</Text>
                <br />
                <Text type="secondary">当发现新的审计问题时发送通知</Text>
              </div>
              <Switch defaultChecked />
            </div>
            <div className={styles.settingRow}>
              <div>
                <Text strong>系统更新</Text>
                <br />
                <Text type="secondary">系统有新版本时发送通知</Text>
              </div>
              <Switch defaultChecked />
            </div>
            <div className={styles.settingRow}>
              <div>
                <Text strong>邮件通知</Text>
                <br />
                <Text type="secondary">通过邮件接收重要通知</Text>
              </div>
              <Switch />
            </div>
          </Space>
        </Card>
      ),
    },
    {
      key: 'system',
      label: (
        <span>
          <SettingOutlined />
          系统设置
        </span>
      ),
      children: (
        <Card>
          <Typography.Title level={5}>常规设置</Typography.Title>
          <Form layout="vertical" className={styles.narrowForm}>
            <Form.Item label="语言">
              <Select defaultValue="zh-CN">
                <Select.Option value="zh-CN">简体中文</Select.Option>
                <Select.Option value="en-US">English</Select.Option>
              </Select>
            </Form.Item>
            <Form.Item label="时区">
              <Select defaultValue="Asia/Shanghai">
                <Select.Option value="Asia/Shanghai">中国标准时间 (UTC+8)</Select.Option>
              </Select>
            </Form.Item>
            <Form.Item label="每页显示条数">
              <Select defaultValue="10">
                <Select.Option value="10">10条</Select.Option>
                <Select.Option value="20">20条</Select.Option>
                <Select.Option value="50">50条</Select.Option>
              </Select>
            </Form.Item>
          </Form>

          <Divider />

          <Typography.Title level={5}>AI设置</Typography.Title>
          <Form layout="vertical" className={styles.narrowForm}>
            <Form.Item label="默认AI模型">
              <Select defaultValue="qwen">
                <Select.Option value="qwen">Qwen3 8B (本地)</Select.Option>
                <Select.Option value="gpt4">GPT-4</Select.Option>
                <Select.Option value="deepseek">DeepSeek</Select.Option>
              </Select>
            </Form.Item>
            <Form.Item label="检索相似度阈值">
              <Input type="number" defaultValue={0.7} min={0} max={1} step={0.1} />
            </Form.Item>
          </Form>
        </Card>
      ),
    },
  ]

  return (
    <div className={styles.container}>
      <PageHeader
        title="系统设置"
        subtitle="管理个人资料、安全设置、通知偏好和系统配置"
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
          保存设置
        </Button>
      </div>

      <Modal
        title="设置双因素认证"
        open={mfaModalVisible}
        onCancel={() => setMfaModalVisible(false)}
        footer={null}
      >
        <Space direction="vertical" style={{ width: '100%' }} align="center">
          <Typography.Title level={5}>
            请使用身份验证器扫描下方二维码
          </Typography.Title>
          {mfaSetupData?.qr_code_url && (
            <QRCode value={mfaSetupData.qr_code_url} size={200} />
          )}
          <Text type="secondary">密钥: {mfaSetupData?.secret}</Text>
          <Divider />
          <Form form={mfaForm} layout="vertical" style={{ width: '100%' }}>
            <Form.Item
              label="请输入验证码"
              name="token"
              rules={[{ required: true, message: '请输入验证码' }]}
            >
              <Input.OTP length={6} />
            </Form.Item>
            <Button type="primary" block onClick={handleMFAVerify}>
              验证并启用
            </Button>
          </Form>
        </Space>
      </Modal>
    </div>
  )
}

export default Settings
