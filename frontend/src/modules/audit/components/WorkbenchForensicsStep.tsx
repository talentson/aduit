import ForensicsPanel from './ForensicsPanel'
import type { EvidenceListStatus } from '../workbench/workbenchGuards'

export default function WorkbenchForensicsStep(props: {
  projectId: string
  projectName: string
  onEvidenceState: (status: EvidenceListStatus, count: number) => void
  onDirtyChange: (dirty: boolean) => void
}) {
  return (
    <div data-testid="workbench-step-forensics">
      <div>{props.projectName}</div>
      <ForensicsPanel
        projectId={props.projectId}
        onEvidenceState={props.onEvidenceState}
        onDirtyChange={props.onDirtyChange}
        showFilters={false}
        showSizeChanger={false}
      />
    </div>
  )
}
