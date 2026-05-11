# 设置每日数据质量巡检计划任务
$TaskName = "AuditSystem-DailyQualityInspection"
$ScriptPath = "E:\audit\scripts\scheduled\daily_quality_inspection.py"
$PythonExe = (Get-Command python).Source

$Action = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$ScriptPath`""
$Trigger = New-ScheduledTaskTrigger -Daily -At "09:00AM"
$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Principal $Principal -Description "审计系统每日数据质量巡检"

Write-Host "已创建每日9:00自动巡检任务: $TaskName"
Write-Host "手动运行: python `"$ScriptPath`""
Write-Host "查看任务: Get-ScheduledTask -TaskName $TaskName"
