# start.ps1 - 审计系统快速启动脚本

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "   审计工作平台 v5.1.0 启动脚本" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 检查虚拟环境
if (-not (Test-Path ".venv\Scripts\Activate.ps1")) {
    Write-Host "✗ 虚拟环境不存在，请先运行: python -m venv .venv" -ForegroundColor Red
    exit 1
}

# 激活虚拟环境
Write-Host "→ 激活虚拟环境..." -ForegroundColor Yellow
.venv\Scripts\Activate.ps1

# 检查必要依赖
Write-Host "→ 检查依赖..." -ForegroundColor Yellow
python -c "import fastapi, uvicorn" 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "✗ 缺少依赖，正在安装..." -ForegroundColor Yellow
    pip install -e ".[dev]" -q
}

# 启动后端
Write-Host ""
Write-Host "→ 启动后端服务 (端口 4080)..." -ForegroundColor Green
Write-Host "   API 文档: http://localhost:4080/docs" -ForegroundColor Gray
Write-Host "   健康检查: http://localhost:4080/health" -ForegroundColor Gray
Write-Host ""
Write-Host "按 Ctrl+C 停止服务" -ForegroundColor Yellow
Write-Host ""

# 启动 Uvicorn
uvicorn app.main:app --host 0.0.0.0 --port 4080 --reload
