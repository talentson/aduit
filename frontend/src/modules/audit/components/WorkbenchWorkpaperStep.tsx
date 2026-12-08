import WorkpaperPanel from './WorkpaperPanel'

export default function WorkbenchWorkpaperStep(props: {
  projectId: string
  projectName: string
  onDirtyChange: (dirty: boolean) => void
}) {
  return (
    <div data-testid="workbench-step-workpaper">
      <div>{props.projectName}</div>
      <WorkpaperPanel
        projectId={props.projectId}
        onDirtyChange={props.onDirtyChange}
        showSizeChanger={false}
      />
    </div>
  )
}
