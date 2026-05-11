# deploy-simple.ps1 - 简化版部署脚本

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "   审计工作平台 v5.1.0 部署脚本" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 检查Python
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "错误: Python未安装，请先安装Python 3.8+" -ForegroundColor Red
    exit 1
}

# 检查虚拟环境
if (-not (Test-Path ".venv\Scripts\Activate.ps1")) {
    Write-Host "创建虚拟环境..." -ForegroundColor Yellow
    python -m venv .venv
}

# 激活虚拟环境
Write-Host "激活虚拟环境..." -ForegroundColor Yellow
.venv\Scripts\Activate.ps1

# 安装依赖
Write-Host "安装依赖..." -ForegroundColor Yellow
pip install --upgrade pip -q
pip install -e ".[dev]" -q

if ($LASTEXITCODE -ne 0) {
    Write-Host "错误: 依赖安装失败" -ForegroundColor Red
    exit 1
}

# 启动服务
Write-Host "启动服务..." -ForegroundColor Green
Write-Host "API文档: http://localhost:4080/docs" -ForegroundColor Gray
Write-Host "健康检查: http://localhost:4080/health" -ForegroundColor Gray
Write-Host "按 Ctrl+C 停止服务" -ForegroundColor Yellow
Write-Host ""

# 启动Uvicorn
uvicorn app.main:app --host 0.0.0.0 --port 4080 --reload --log-level info
