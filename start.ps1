# start.ps1 - 审计系统可靠启动脚本
# R0 重构 (2026-06-06):
#   - 移除 --reload (reload 模式触发双重进程,父 reloader 与子 worker 竞争 SQLite)
#   - 启动前清理陈旧 .startup.lock (历史残留)
#   - workers=1 显式 (SQLite 锁安全)
#   - 不再静默降级: 失败立即退出

param([int]$Port = 0)

# ─── 端口解析 ───
if ($Port -le 0) {
    if ($env:PORT -and $env:PORT -match "^\d+$") {
        $Port = [int]$env:PORT
    } elseif (Test-Path ".env") {
        $envPort = Select-String -Path ".env" -Pattern "^PORT\s*=\s*(\d+)" -ErrorAction SilentlyContinue
        if ($envPort) { $Port = [int]$envPort.Matches[0].Groups[1].Value } else { $Port = 8000 }
    } else {
        $Port = 8000
    }
}

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "   审计工作平台 v7.0 启动脚本" -ForegroundColor Cyan
Write-Host "   端口: $Port" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# ─── 1. 清理陈旧锁文件 ───
$lockFile = ".\data\.startup.lock"
if (Test-Path $lockFile) {
    Remove-Item $lockFile -Force
    Write-Host "[清理] 删除陈旧锁文件: $lockFile" -ForegroundColor Yellow
}

# ─── 2. 激活虚拟环境 ───
if (-not (Test-Path ".\.venv\Scripts\Activate.ps1")) {
    Write-Host "[FATAL] 虚拟环境不存在,请先运行: python -m venv .venv" -ForegroundColor Red
    exit 1
}
Write-Host "[步骤] 激活虚拟环境..." -ForegroundColor Green
.venv\Scripts\Activate.ps1

# ─── 3. 启动 uvicorn (无 --reload, workers=1) ───
Write-Host "[步骤] 启动后端服务 (端口 $Port)..." -ForegroundColor Green
Write-Host "   API 文档:  http://localhost:$Port/api/docs" -ForegroundColor Gray
Write-Host "   健康检查:  http://localhost:$Port/api/v1/health/live" -ForegroundColor Gray
Write-Host "   登录口令:  见 DEFAULT_ADMIN_PASSWORD 或 data/.generated_admin_password" -ForegroundColor Gray
Write-Host ""
Write-Host "按 Ctrl+C 停止服务" -ForegroundColor Yellow
Write-Host ""

uvicorn app.main:app --host 0.0.0.0 --port $Port --workers 1
