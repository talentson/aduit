import { useEffect, useState } from 'react'
import { Alert, Button, Input, Space, Table, Tag, message } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { workbenchCaseAPI } from '../../../api'
import type { GateFinding, GateResult, WarningAcceptance } from '../../../api/workbenchCase'

interface PreparationGatePanelProps {
  projectId: string
  onGateChange: (result: GateResult | null) => void
}

export default function PreparationGatePanel({ projectId, onGateChange }: PreparationGatePanelProps) {
  const [gate, setGate] = useState<GateResult | null>(null)
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [reasons, setReasons] = useState<Record<string, string>>({})
  const [accepting, setAccepting] = useState<string | null>(null)

  const publish = (result: GateResult | null) => {
    setGate(result)
    onGateChange(result)
  }

  const loadLatest = async () => {
    setLoading(true)
    setError(null)
    try {
      const result = await workbenchCaseAPI.getLatestGate(projectId)
      publish(result.executed ? result : null)
    } catch (err) {
      setError(err instanceof Error ? err.message : '最近门禁结果读取失败')
      publish(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadLatest()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId])

  const run = async () => {
    setRunning(true)
    setError(null)
    try {
      const result = await workbenchCaseAPI.runPreparationGates(projectId)
      publish(result)
      if (result.errors) message.error(`检查完成：${result.errors} 个 ERROR，不能进入实施`)
      else if (result.warnings) message.warning(`检查完成：${result.warnings} 个 WARN 需要逐项处置`)
      else message.success('检查完成：0 ERROR / 0 WARN')
    } catch (err) {
      setError(err instanceof Error ? err.message : '门禁执行失败；不能视为通过')
      publish(null)
    } finally {
      setRunning(false)
    }
  }

  const accept = async (finding: GateFinding) => {
    const reason = (reasons[finding.fingerprint] ?? '').trim()
    if (reason.length < 5) {
      message.warning('请填写至少 5 个字符的具体理由')
      return
    }
    setAccepting(finding.fingerprint)
    try {
      const response = await workbenchCaseAPI.acceptWarning(projectId, finding.fingerprint, reason)
      publish(response.gate)
      setReasons((current) => ({ ...current, [finding.fingerprint]: '' }))
      message.success('已记录本次 WARN 接受；文书或规则变化后需重新处置')
    } catch (err) {
      message.error(err instanceof Error ? err.message : 'WARN 接受失败')
    } finally {
      setAccepting(null)
    }
  }

  const acceptanceFor = (fingerprint: string): WarningAcceptance | undefined =>
    gate?.acceptances.find((item) => item.fingerprint === fingerprint)

  const columns: ColumnsType<GateFinding> = [
    {
      title: '级别', dataIndex: 'level', width: 90,
      render: (level: string) => <Tag color={level === 'ERROR' ? 'red' : 'orange'}>{level}</Tag>,
    },
    { title: '规则码', dataIndex: 'code', width: 190 },
    { title: '说明', dataIndex: 'message' },
    { title: '位置', dataIndex: 'ref', width: 180 },
    { title: '修复建议', dataIndex: 'fix' },
    {
      title: 'WARN 处置', key: 'acceptance', width: 330,
      render: (_, finding) => {
        if (finding.level !== 'WARN') return null
        const accepted = acceptanceFor(finding.fingerprint)
        if (accepted) {
          return (
            <Space direction="vertical" size={2}>
              <Tag color="green">已接受（仅本次指纹）</Tag>
              <span>{accepted.reason}</span>
              <span>{accepted.actor} · {accepted.accepted_at}</span>
            </Space>
          )
        }
        return (
          <Space direction="vertical" size={6} style={{ width: '100%' }}>
            <Input.TextArea
              rows={2}
              value={reasons[finding.fingerprint] ?? ''}
              onChange={(event) => setReasons((current) => ({
                ...current, [finding.fingerprint]: event.target.value,
              }))}
              placeholder="逐项填写暂缓/接受理由（至少 5 字）"
            />
            <Button
              size="small"
              loading={accepting === finding.fingerprint}
              onClick={() => void accept(finding)}
            >
              确认接受此 WARN
            </Button>
          </Space>
        )
      },
    },
  ]

  return (
    <section data-testid="preparation-gate-panel" style={{ marginTop: 24 }}>
      <Space direction="vertical" size={12} style={{ width: '100%' }}>
        <Space wrap>
          <Button type="primary" loading={running} onClick={() => void run()}>重新运行准备门禁</Button>
          <Button loading={loading} onClick={() => void loadLatest()}>刷新最近结果</Button>
          {gate ? <Tag>退出码 {gate.exit_code ?? '未执行'}</Tag> : null}
        </Space>
        <Alert
          type="info"
          showIcon
          message="门禁通过只表示副本数据满足软件规则"
          description="不代表真实送达、签署、盖章、反馈或法定程序已完成。范围固定为本项目的准备阶段，台账来源为案卷 SQLite。"
        />
        {error ? <Alert type="error" showIcon message="门禁未完成，不能视为通过" description={error} /> : null}
        {!error && !gate && !loading ? (
          <Alert type="warning" showIcon message="尚无已执行的准备门禁结果" description="请实际运行检查；不能用空结果代替通过。" />
        ) : null}
        {gate ? (
          <>
            <Space wrap>
              <Tag color={gate.errors ? 'red' : 'green'}>ERROR {gate.errors}</Tag>
              <Tag color={gate.warnings ? 'orange' : 'green'}>WARN {gate.warnings}</Tag>
              <Tag color={gate.can_advance ? 'green' : 'red'}>
                {gate.can_advance ? '技术上可进入实施' : '尚不满足进入实施条件'}
              </Tag>
              {gate.fresh === false ? <Tag color="orange">最近报告快照；请重新检查确认当前状态</Tag> : null}
            </Space>
            <span>报告：{gate.report_path ?? '无'} {gate.report_sha256 ? `· SHA-256 ${gate.report_sha256.slice(0, 12)}…` : ''}</span>
            <Table
              rowKey="fingerprint"
              columns={columns}
              dataSource={gate.findings}
              pagination={false}
              size="small"
              scroll={{ x: 1000 }}
              locale={{ emptyText: '本次检查无 ERROR / WARN' }}
            />
          </>
        ) : null}
      </Space>
    </section>
  )
}
