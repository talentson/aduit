# A4 复盘：未保存确认与离开保护

- 脏状态由第 1 步新建项目表单、第 2 步和第 3 步的 `onDirtyChange`（打开新建/编辑表单为 true，提交成功或取消并 resetFields 后为 false）汇总到壳层 `dirty`。
- `useUnsavedChanges(dirty)` 在 dirty 时注册 `beforeunload`（覆盖刷新/关闭）；`confirmLeave()` 调用 `window.confirm('当前步骤有未保存的内容，确定要离开吗？')`，取消返回 false。
- 壳层在「上一步」「下一步」、以及会改变 `projectId` 的 `onOpened`（打开或新建项目）之前调用 `confirmLeave()`，为 false 则不 navigate。干净状态可直接离开。
- 无效项目自动退回、第 3 步门禁自动退回第 2 步，属于纠错导航，不弹未保存确认，以免卡住错误页。
- 登录过期仍走现有 `ProtectedRoute` → `/login`，未在向导里另做登录框。
- 本阶段仍不构成工作台落地。
