# start-all.ps1 - 同时启动后端和前端

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "   审计工作平台 - 完整启动" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 启动后端（在新窗口）
Write-Host "→ 启动后端服务..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; .\start.ps1"

# 等待2秒
Start-Sleep -Seconds 2

# 启动前端（在新窗口）
if (Test-Path "frontend\package.json") {
    Write-Host "→ 启动前端服务..." -ForegroundColor Green
    Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD\frontend'; npm run dev"
} else {
    Write-Host "⚠ 前端目录不存在，仅启动后端" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "✓ 服务启动中..." -ForegroundColor Green
Write-Host ""
Write-Host "后端: http://localhost:4080" -ForegroundColor Cyan
Write-Host "前端: http://localhost:8080" -ForegroundColor Cyan
Write-Host "API文档: http://localhost:4080/docs" -ForegroundColor Cyan
Write-Host ""
Write-Host "提示: 两个新窗口已打开，关闭它们可停止服务" -ForegroundColor Yellow
