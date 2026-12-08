export type WorkbenchStep = 1 | 2 | 3

export function parseWorkbenchStep(stepParam: string | null, hasProject: boolean): WorkbenchStep {
  if (stepParam === '1' || stepParam === '2' || stepParam === '3') {
    return Number(stepParam) as WorkbenchStep
  }
  return hasProject ? 2 : 1
}

export function workbenchPath(projectId?: string, step?: WorkbenchStep): string {
  if (!projectId) return '/audit/workbench'
  const resolved: WorkbenchStep = step ?? 2
  return `/audit/workbench/${projectId}?step=${resolved}`
}
