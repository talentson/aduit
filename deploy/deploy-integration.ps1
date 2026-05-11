# deploy-integration.ps1 - 审计系统集成部署脚本
# 实现数据处理流程的全自动化部署

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "   审计工作平台 v5.1.0 集成部署脚本" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# 检查系统环境
Write-Host "→ 检查系统环境..." -ForegroundColor Yellow

# 检查PowerShell版本
if ($PSVersionTable.PSVersion.Major -lt 5) {
    Write-Host "✗ PowerShell版本过低，需要PowerShell 5.0或更高版本" -ForegroundColor Red
    exit 1
}

# 检查Python
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "✗ Python未安装，请先安装Python 3.8+" -ForegroundColor Red
    exit 1
}

$pythonVersion = python --version 2>&1
Write-Host "  Python版本: $pythonVersion" -ForegroundColor Gray

# 检查Docker
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "✗ Docker未安装，请先安装Docker Desktop" -ForegroundColor Red
    Write-Host "  注意: 开发环境可以不使用Docker，将使用本地启动模式" -ForegroundColor Yellow
    $useDocker = $false
} else {
    $dockerVersion = docker --version
    Write-Host "  Docker版本: $dockerVersion" -ForegroundColor Gray
    $useDocker = $true
}

# 检查项目结构
Write-Host "→ 检查项目结构..." -ForegroundColor Yellow

$requiredDirs = @("app", "data", "scripts", "tests")
foreach ($dir in $requiredDirs) {
    if (-not (Test-Path $dir)) {
        Write-Host "✗ 缺少目录: $dir" -ForegroundColor Red
        exit 1
    }
}

# 检查配置文件
if (-not (Test-Path ".env.example")) {
    Write-Host "✗ 缺少配置文件: .env.example" -ForegroundColor Red
    exit 1
}

if (-not (Test-Path ".env")) {
    Write-Host "→ 复制配置文件..." -ForegroundColor Yellow
    Copy-Item ".env.example" ".env"
    Write-Host "  已创建 .env 文件，请根据需要修改配置" -ForegroundColor Green
}

# 安装依赖
Write-Host "→ 安装项目依赖..." -ForegroundColor Yellow

if (-not (Test-Path ".venv")) {
    Write-Host "  创建虚拟环境..." -ForegroundColor Gray
    python -m venv .venv
}

# 激活虚拟环境
Write-Host "  激活虚拟环境..." -ForegroundColor Gray
.venv\Scripts\Activate.ps1

# 升级pip
Write-Host "  升级pip..." -ForegroundColor Gray
pip install --upgrade pip -q

# 安装依赖
Write-Host "  安装项目依赖..." -ForegroundColor Gray
pip install -e ".[dev]" -q

if ($LASTEXITCODE -ne 0) {
    Write-Host "✗ 依赖安装失败" -ForegroundColor Red
    exit 1
}

Write-Host "  依赖安装成功" -ForegroundColor Green

# 初始化向量库
Write-Host "→ 初始化向量库..." -ForegroundColor Yellow

if (Test-Path "populate_vector_store.py") {
    Write-Host "  执行向量库填充..." -ForegroundColor Gray
    python populate_vector_store.py
    
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  向量库填充成功" -ForegroundColor Green
    } else {
        Write-Host "⚠ 向量库填充失败，将在服务启动时自动尝试" -ForegroundColor Yellow
    }
} else {
    Write-Host "  未找到向量库填充脚本，将在服务启动时自动初始化" -ForegroundColor Yellow
}

# 启动服务
Write-Host "→ 启动服务..." -ForegroundColor Yellow

if ($useDocker) {
    # 使用Docker启动
    Write-Host "  使用Docker Compose启动服务..." -ForegroundColor Gray
    
    # 检查docker-compose是否可用
    if (Get-Command docker-compose -ErrorAction SilentlyContinue) {
        Write-Host "  启动开发环境服务..." -ForegroundColor Gray
        docker-compose up -d
        
        if ($LASTEXITCODE -eq 0) {
            Write-Host "  Docker服务启动成功" -ForegroundColor Green
            Write-Host "  服务地址: http://localhost:8080" -ForegroundColor Green
            Write-Host "  API文档: http://localhost:8080/docs" -ForegroundColor Green
        } else {
            Write-Host "✗ Docker服务启动失败" -ForegroundColor Red
            exit 1
        }
    } else {
        Write-Host "⚠ docker-compose未找到，将使用本地启动模式" -ForegroundColor Yellow
        $useDocker = $false
    }
}

if (-not $useDocker) {
    # 本地启动模式
    Write-Host "  使用本地模式启动服务..." -ForegroundColor Gray
    
    # 启动后端服务
    Write-Host "  启动后端服务 (端口 4080)..." -ForegroundColor Green
    Write-Host "  API文档: http://localhost:4080/docs" -ForegroundColor Gray
    Write-Host "  健康检查: http://localhost:4080/health" -ForegroundColor Gray
    Write-Host ""  
    Write-Host "  按 Ctrl+C 停止服务" -ForegroundColor Yellow
    Write-Host ""  
    
    # 启动Uvicorn
    uvicorn app.main:app --host 0.0.0.0 --port 4080 --reload --log-level info
}
