import { useEffect, useState } from 'react'
import { Alert, Button, Steps, message } from 'antd'
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { auditAPI, workbenchCaseAPI } from '../../../api'
import { useAuditStore } from '../../../stores/audit'
import { parseError } from '../../../utils/errorHandler'
import {
  parseWorkbenchStep,
  workbenchPath,
  type WorkbenchStep,
} from '../workbench/workbenchUrl'
import { canVisitStep, step3Gate, type EvidenceListStatus, type Step3Gate } from '../workbench/workbenchGuards'
import { useUnsavedChanges } from '../workbench/useUnsavedChanges'
import type { AuditProject } from '../../../types'
import type { GateResult } from '../../../api'
import WorkbenchProjectStep from '../components/WorkbenchProjectStep'
import WorkbenchPreparationStep from '../components/WorkbenchPreparationStep'
import WorkbenchForensicsStep from '../components/WorkbenchForensicsStep'
import WorkbenchEvidenceStep from '../components/WorkbenchEvidenceStep'
import WorkbenchWorkpaperReadOnlyStep from '../components/WorkbenchWorkpaperReadOnlyStep'
import WorkbenchWorkpaperStep from '../components/WorkbenchWorkpaperStep'
import styles from './Workbench.module.css'

type CaseMode = 'idle' | 'checking' | 'bound' | 'unbound' | 'error'

function loadErrorMessage(err: unknown): string {
  if (err instanceof Error) return parseError(err).message
  if (
    typeof err === 'object' &&
    err &&
    'message' in err &&
    typeof (err as { message: unknown }).message === 'string' &&
    (err as { message: string }).message.trim()
  ) {
    return (err as { message: string }).message.trim()
  }
  return parseError(err).message
}

function errorStatus(err: unknown): number | undefined {
  if (err && typeof err === 'object' && 'status' in err) {
    const status = (err as { status?: unknown }).status
    if (typeof status === 'number') return status
  }
  return parseError(err).status
}

function step3GateMessage(gate: Step3Gate): string | null {
  if (gate === 'blocked-empty') return '该项目还没有取证，请先至少完成一条取证后再写底稿'
  if (gate === 'blocked-load-error') return '取证列表读取失败，无法进入第 3 步。请重试。'
  if (gate === 'blocked-loading') return '正在加载取证列表，请稍候'
  return null
}

function resolveStep(
  requested: WorkbenchStep,
  loadedId: string | undefined,
  gate: ReturnType<typeof step3Gate>,
): WorkbenchStep {
  if (canVisitStep(requested, loadedId, gate)) return requested
  if (canVisitStep(2, loadedId, gate)) return 2
  return 1
}

export default function Workbench() {
  const { projectId } = useParams<{ projectId: string }>()
  const [searchParams] = useSearchParams()
  const location = useLocation()
  const navigate = useNavigate()
  const setCurrentProject = useAuditStore((s) => s.setCurrentProject)
  const navError = (location.state as { workbenchError?: string } | null)?.workbenchError

  const [project, setProject] = useState<AuditProject | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [caseMode, setCaseMode] = useState<CaseMode>('idle')
  const [caseError, setCaseError] = useState<string | null>(null)
  const [bindingAttempt, setBindingAttempt] = useState(0)
  const [evidenceStatus, setEvidenceStatus] = useState<EvidenceListStatus>('idle')
  const [evidenceCount, setEvidenceCount] = useState(0)
  const [dirty, setDirty] = useState(false)
  const [preparationGate, setPreparationGate] = useState<GateResult | null>(null)
  const [gateMessage, setGateMessage] = useState<string | null>(null)
  const { confirmLeave, syncDirty } = useUnsavedChanges(dirty)
  const onDirtyChange = (value: boolean) => {
    // 新建项目提交成功时会先清 dirty 再立刻 onOpened；必须同步写进 ref，
    // 否则 confirmLeave 仍读到「表单打开」的旧渲染值，Playwright 默认取消
    // window.confirm，行程就会停在第 1 步。
    syncDirty(value)
    setDirty(value)
  }

  const rawStep = searchParams.get('step')
  const requestedStep = parseWorkbenchStep(
    rawStep === 'prepare' ? '1' : rawStep,
    Boolean(projectId && project),
  )
  const gate = step3Gate(evidenceStatus, evidenceCount)
  const loadedId = project?.id
  const isBound = caseMode === 'bound'
  const preparationBlocked = isBound && !preparationGate?.can_advance
  const actualStep = isBound
    ? (requestedStep > 1 && preparationBlocked ? 1 : requestedStep)
    : resolveStep(requestedStep, loadedId, gate)

  useEffect(() => {
    let cancelled = false
    if (!projectId) {
      setProject(null)
      setCaseMode('idle')
      return
    }
    setCaseMode('checking')
    setCaseError(null)
    auditAPI
      .get(projectId)
      .then((item) => {
        if (cancelled) return
        setProject(item)
        setLoadError(null)
        setCurrentProject(item)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        const reason = loadErrorMessage(err)
        message.error(reason)
        setCurrentProject(null)
        setProject(null)
        setCaseMode('idle')
        setLoadError(reason)
        navigate(workbenchPath(), { replace: true, state: { workbenchError: reason } })
      })
    return () => {
      cancelled = true
    }
  }, [projectId, navigate, setCurrentProject])

  useEffect(() => {
    if (!loadedId) return
    let cancelled = false
    setCaseMode('checking')
    setCaseError(null)
    workbenchCaseAPI
      .getBinding(loadedId)
      .then(() => {
        if (!cancelled) setCaseMode('bound')
      })
      .catch((err: unknown) => {
        if (cancelled) return
        if (errorStatus(err) === 404) {
          setCaseMode('unbound')
          return
        }
        setCaseMode('error')
        setCaseError(loadErrorMessage(err))
      })
    return () => {
      cancelled = true
    }
  }, [loadedId, bindingAttempt])

  useEffect(() => {
    if (!loadedId || isBound) return
    if (requestedStep !== 3) return
    if (gate === 'blocked-loading') return
    if (!canVisitStep(3, loadedId, gate)) {
      const warning = step3GateMessage(gate)
      if (warning) {
        setGateMessage(warning)
        message.warning(warning)
      }
      navigate(workbenchPath(loadedId, 2), { replace: true })
    }
  }, [requestedStep, loadedId, gate, navigate, isBound])

  const onPrev = () => {
    if (actualStep <= 1) return
    if (!confirmLeave()) return
    navigate(workbenchPath(loadedId, (actualStep - 1) as WorkbenchStep))
  }

  const onNext = () => {
    if (actualStep === 1) {
      if (!loadedId) {
        message.warning('请先选择或新建一个项目')
        return
      }
      if (isBound && !preparationGate?.can_advance) {
        message.warning('请先实际运行准备门禁；ERROR 必须修复，WARN 必须逐项处置')
        return
      }
      if (!confirmLeave()) return
      navigate(workbenchPath(loadedId, 2))
      return
    }
    if (actualStep === 2) {
      if (!isBound && !canVisitStep(3, loadedId, gate)) {
        const warning = step3GateMessage(gate)
        if (warning) {
          setGateMessage(warning)
          message.warning(warning)
        }
        if (loadedId) navigate(workbenchPath(loadedId, 2))
        return
      }
      if (!confirmLeave()) return
      setGateMessage(null)
      navigate(workbenchPath(loadedId, 3))
    }
  }

  const openProject = (id: string, initialStep?: 'prepare') => {
    if (!confirmLeave()) return
    setDirty(false)
    const target = workbenchPath(id, initialStep === 'prepare' ? 1 : 2)
    navigate(initialStep === 'prepare' ? target.replace('step=1', 'step=prepare') : target)
  }

  const caseBlocksContent = Boolean(
    project && (caseMode === 'checking' || caseMode === 'error'),
  )

  return (
    <div className={styles.shell}>
      <Steps
        current={actualStep - 1}
        items={isBound ? [
          { title: '准备信息' },
          { title: '案卷取证' },
          { title: '案卷底稿' },
        ] : [
          { title: '选择或新建项目' },
          { title: '取证' },
          { title: '写底稿' },
        ]}
      />
      {loadError || navError ? <div>{loadError || navError}</div> : null}
      {gateMessage ? <div>{gateMessage}</div> : null}
      {project && caseMode === 'checking' ? (
        <Alert type="info" showIcon message="正在确认项目是否绑定案卷；确认前不会写入平台取证或底稿。" />
      ) : null}
      {project && caseMode === 'error' ? (
        <Alert
          type="error"
          showIcon
          message="案卷绑定状态读取失败"
          description={caseError}
          action={<Button onClick={() => setBindingAttempt((value) => value + 1)}>重试</Button>}
        />
      ) : null}
      {!caseBlocksContent && actualStep === 1 ? (
        <div data-testid="workbench-step-project">
          {isBound && project ? (
            <WorkbenchPreparationStep
              projectId={project.id}
              onDirtyChange={onDirtyChange}
              onGateChange={setPreparationGate}
            />
          ) : (
            <WorkbenchProjectStep onOpened={openProject} onDirtyChange={onDirtyChange} />
          )}
        </div>
      ) : null}
      {!caseBlocksContent && actualStep === 2 && project ? (
        isBound ? (
          <div data-testid="workbench-case-evidence">
            <WorkbenchEvidenceStep projectId={project.id} />
          </div>
        ) : (
          <WorkbenchForensicsStep
            projectId={project.id}
            projectName={project.name}
            onEvidenceState={(status, count) => {
              setEvidenceStatus(status)
              setEvidenceCount(count)
            }}
            onDirtyChange={onDirtyChange}
          />
        )
      ) : null}
      {!caseBlocksContent && actualStep === 3 && project ? (
        isBound ? (
          <div data-testid="workbench-case-workpaper">
            <WorkbenchWorkpaperReadOnlyStep projectId={project.id} />
          </div>
        ) : (
          <WorkbenchWorkpaperStep
            projectId={project.id}
            projectName={project.name}
            onDirtyChange={onDirtyChange}
          />
        )
      ) : null}
      {actualStep > 1 ? <Button onClick={onPrev}>上一步</Button> : null}
      {actualStep < 3 ? <Button onClick={onNext}>下一步</Button> : null}
    </div>
  )
}
