import type { WorkbenchStep } from './workbenchUrl'

export type EvidenceListStatus = 'idle' | 'loading' | 'ok' | 'error'
export type Step3Gate = 'pass' | 'blocked-empty' | 'blocked-load-error' | 'blocked-loading'

export function step3Gate(status: EvidenceListStatus, count: number): Step3Gate {
  if (status === 'loading' || status === 'idle') return 'blocked-loading'
  if (status === 'error') return 'blocked-load-error'
  if (count < 1) return 'blocked-empty'
  return 'pass'
}

export function canVisitStep(
  step: WorkbenchStep,
  projectId: string | undefined,
  gate: Step3Gate,
): boolean {
  if (step === 1) return true
  if (!projectId) return false
  if (step === 2) return true
  return gate === 'pass'
}
