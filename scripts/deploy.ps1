# 审计系统自动化部署脚本 (PowerShell)
# 支持开发环境、测试环境和生产环境部署

param(
    [Parameter(Position=0)]
    [ValidateSet('dev', 'test', 'prod')]
    [string]$Environment = 'dev',

    [switch]$Build,
    [switch]$Logs,
    [switch]$Clean,
    [switch]$Help
)

# 版本信息
$VERSION = python -c "import sys; sys.path.insert(0, '.'); from app.core.version import VERSION; print(VERSION)"

# 颜色定义
function Write-Info { param($Message) Write-Host "[INFO] $Message" -ForegroundColor Cyan }
function Write-Success { param($Message) Write-Host "[OK] $Message" -ForegroundColor Green }
function Write-Warning { param($Message) Write-Host "[WARN] $Message" -ForegroundColor Yellow }
function Write-Error { param($Message) Write-Host "[ERROR] $Message" -ForegroundColor Red }

# 显示帮助
function Show-Help {
    @"
审计系统部署脚本

用法: .\deploy.ps1 [环境] [选项]

环境:
    dev     开发环境 (默认)
    test    测试环境
    prod    生产环境

选项:
    -Help      显示帮助
    -Build     强制重新构建镜像
    -Logs      部署后显示日志
    -Clean     清理旧数据和镜像

示例:
    .\deploy.ps1 dev           # 部署开发环境
    .\deploy.ps1 prod -Build   # 生产环境并重新构建
    .\deploy.ps1 test -Clean   # 清理并部署测试环境
"@
}

# 检查依赖
function Test-Dependencies {
    Write-Info "检查依赖..."

    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Write-Error "Docker 未安装"
        exit 1
    }

    if (-not (Get-Command docker-compose -ErrorAction SilentlyContinue)) {
        Write-Error "Docker Compose 未安装"
        exit 1
    }

    Write-Success "依赖检查通过"
}

# 选择环境配置
function Select-Environment {
    switch ($Environment) {
        'dev' {
            $script:ComposeFile = "docker-compose.yml"
            Write-Info "部署环境: 开发环境"
        }
        'test' {
            $script:ComposeFile = "docker-compose.yml"
            Write-Info "部署环境: 测试环境"
        }
        'prod' {
            $script:ComposeFile = "docker-compose.prod.yml"
            Write-Info "部署环境: 生产环境"
        }
    }
}

# 清理旧数据
function Clear-OldData {
    Write-Warning "清理旧数据和镜像..."
    docker-compose -f $ComposeFile down -v --remove-orphans
    docker system prune -f
    Write-Success "清理完成"
}

# 构建镜像
function Build-Images {
    Write-Info "构建Docker镜像..."
    docker-compose -f $ComposeFile build --no-cache
    Write-Success "镜像构建完成"
}

# 部署服务
function Deploy-Services {
    Write-Info "部署服务..."

    # 创建必要目录
    @('data', 'logs', 'uploads', 'monitoring/grafana/dashboards', 'monitoring/grafana/datasources') | ForEach-Object {
        New-Item -ItemType Directory -Force -Path $_ | Out-Null
    }

    # 启动服务
    docker-compose -f $ComposeFile up -d

    Write-Success "服务部署完成"
}

# 等待服务就绪
function Wait-ForServices {
    Write-Info "等待服务就绪..."

    $maxAttempts = 30
    $attempt = 1

    while ($attempt -le $maxAttempts) {
        try {
            $response = Invoke-WebRequest -Uri "http://localhost:8080/health" -UseBasicParsing -ErrorAction SilentlyContinue
            if ($response.StatusCode -eq 200) {
                Write-Success "服务已就绪"
                return $true
            }
        }
        catch {
            Write-Host "." -NoNewline
        }
        Start-Sleep -Seconds 2
        $attempt++
    }

    Write-Error "服务启动超时"
    return $false
}

# 显示服务状态
function Show-Status {
    Write-Info "服务状态:"
    docker-compose -f $ComposeFile ps

    Write-Info "`n访问地址:"
    Write-Host "  - 应用: http://localhost:8080"
    Write-Host "  - API文档: http://localhost:8080/docs"

    if ($Environment -eq 'prod') {
        Write-Host "  - Grafana: http://localhost:3000 (admin/admin)"
        Write-Host "  - Prometheus: http://localhost:9090"
    }
}

# 显示日志
function Show-Logs {
    Write-Info "显示服务日志..."
    docker-compose -f $ComposeFile logs -f
}

# 主函数
function Main {
    Write-Host "========================================" -ForegroundColor Blue
    Write-Host "  审计系统部署脚本 v${VERSION}" -ForegroundColor Blue
    Write-Host "========================================" -ForegroundColor Blue
    Write-Host ""

    if ($Help) {
        Show-Help
        exit 0
    }

    # 执行部署流程
    Test-Dependencies
    Select-Environment

    if ($Clean) {
        Clear-OldData
    }

    if ($Build) {
        Build-Images
    }

    Deploy-Services

    if (Wait-ForServices) {
        Show-Status

        if ($Logs) {
            Show-Logs
        }
    }
    else {
        Write-Error "部署失败，请检查日志"
        docker-compose -f $ComposeFile logs
        exit 1
    }
}

# 执行主函数
Main
