# ============================================================
#   Audit System - 一键启动脚本 (Windows PowerShell)
#   功能: 检测依赖 -> 启动服务 -> 健康等待 -> 打开浏览器
#   用法: .\start-all.ps1 [-SkipBrowser] [-Port <port>]
#   端口来源: $env:PORT > .env (PORT=) > 默认 8000
# ============================================================

param(
    [switch]$SkipBrowser,
    [int]$Port = 0
)

$ErrorActionPreference = "Stop"

function Write-ColorOutput {
    param([string]$Message, [string]$Color = "White")
    Write-Host $Message -ForegroundColor $Color
}

function Read-PortFromEnv {
    param([string]$EnvFile)
    if (-not (Test-Path $EnvFile)) { return $null }
    Get-Content $EnvFile -ErrorAction SilentlyContinue | ForEach-Object {
        if ($_ -match "^\s*PORT\s*=\s*(\d+)\s*$") {
            return [int]$Matches[1]
        }
    }
    return $null
}

# ─── 端口解析优先级: -Port 参数 > $env:PORT > .env PORT= > 默认 8000 ───
if ($Port -le 0) {
    if ($env:PORT -and $env:PORT -match "^\d+$") {
        $Port = [int]$env:PORT
    } else {
        $envPort = Read-PortFromEnv ".env"
        if ($envPort) { $Port = $envPort } else { $Port = 8000 }
    }
}

$PROJECT_ROOT = Split-Path -Parent $MyInvocation.MyCommand.Path
$BACKEND_PORT = $Port
$FRONTEND_PORT = 5173
$REDIS_PORT = 6379
$PG_PORT = 5432
$OLLAMA_PORT = 11434

# Round 13: 启动前创建所有必要目录,避免 Start-Process 重定向失败
# 同时清理陈旧的启动锁(若存在)
$lockFile = Join-Path $PROJECT_ROOT "data\.startup.lock"
if (Test-Path $lockFile) {
    try {
        $lockAge = (Get-Date) - (Get-Item $lockFile).LastWriteTime
        if ($lockAge.TotalSeconds -gt 30) {
            Remove-Item $lockFile -Force -ErrorAction SilentlyContinue
            Write-ColorOutput "[OK] 已清理陈旧启动锁 (age=$([int]$lockAge.TotalSeconds)s)" "DarkGray"
        }
    } catch {}
}

$requiredDirs = @(
    (Join-Path $PROJECT_ROOT "logs"),
    (Join-Path $PROJECT_ROOT "data"),
    (Join-Path $PROJECT_ROOT "output"),
    (Join-Path $PROJECT_ROOT "data\chroma"),
    (Join-Path $PROJECT_ROOT "data\uploads"),
    (Join-Path $PROJECT_ROOT "data\cache")
)
foreach ($d in $requiredDirs) {
    if (-not (Test-Path $d)) {
        New-Item -ItemType Directory -Path $d -Force | Out-Null
        Write-ColorOutput "[OK] 已创建目录: $d" "DarkGray"
    }
}

Write-ColorOutput "`n$( '=' * 60 )" "Cyan"
Write-ColorOutput "  Audit System v7.0 - 一键启动 (Windows)" "Cyan"
Write-ColorOutput "  项目路径: $PROJECT_ROOT" "Cyan"
Write-ColorOutput "  后端端口: $BACKEND_PORT (来源: $(if($env:PORT){'env'}else{'默认8000'})" "Cyan"
Write-ColorOutput "$( '=' * 60 )`n" "Cyan"

Set-Location $PROJECT_ROOT

Write-ColorOutput "[1/7] 端口冲突检测..." "Yellow"

$portsToCheck = @{
    $BACKEND_PORT = "Backend API ($BACKEND_PORT)"
    $FRONTEND_PORT = "Frontend Dev ($FRONTEND_PORT)"
    $REDIS_PORT   = "Redis ($REDIS_PORT)"
    $PG_PORT      = "PostgreSQL ($PG_PORT)"
    $OLLAMA_PORT  = "Ollama ($OLLAMA_PORT)"
}

$conflicts = @()
foreach ($port in $portsToCheck.Keys) {
    $connection = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue
    if ($connection) {
        $conflicts += "$($portsToCheck[$port]) 已被占用"
    }
}
if ($conflicts.Count -gt 0) {
    Write-ColorOutput "[!] 发现端口冲突:" "Red"
    foreach ($c in $conflicts) { Write-ColorOutput "    - $c" "Red" }
    Write-ColorOutput "    提示: 可使用 netstat -ano | findstr :<port> 查看进程" "DarkGray"
    Write-ColorOutput "    决策: 若仅 BACKEND 端口被占用,继续启动(可能占用现有服务)" "DarkGray"
} else {
    Write-ColorOutput "[OK] 所有关键端口空闲" "Green"
}

Write-ColorOutput "`n[2/7] Python环境检查..." "Yellow"
try {
    $pythonVersion = python --version 2>&1
    Write-ColorOutput "[OK] Python: $pythonVersion" "Green"
} catch {
    Write-ColorOutput "[FAIL] Python 未安装或不在 PATH 中" "Red"
    Write-ColorOutput "       提示: 请先安装 Python 3.12+ 并加入 PATH" "Red"
    exit 1
}

if (-not (Test-Path "$PROJECT_ROOT\.venv\Scripts\python.exe")) {
    Write-ColorOutput "[!] 虚拟环境不存在,尝试创建..." "Yellow"
    python -m venv .venv
    if (Test-Path "$PROJECT_ROOT\.venv\Scripts\python.exe") {
        Write-ColorOutput "[OK] 虚拟环境创建成功" "Green"
    } else {
        Write-ColorOutput "[WARN] 虚拟环境创建失败,使用系统 Python" "Yellow"
    }
}

Write-ColorOutput "`n[3/7] 依赖安装检查..." "Yellow"
try {
    python -c "import fastapi, uvicorn" 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-ColorOutput "[!] 缺少依赖,正在安装..." "Yellow"
        pip install -r requirements.txt --quiet 2>&1 | Out-Null
    }
    Write-ColorOutput "[OK] 依赖就绪" "Green"
} catch {
    Write-ColorOutput "[FAIL] 依赖检查失败: $_" "Red"
    exit 1
}

Write-ColorOutput "`n[4/7] 外部依赖服务检测..." "Yellow"

$pgReady = $false
try {
    $pgTest = pg_isready -h localhost -p $PG_PORT 2>&1
    if ($LASTEXITCODE -eq 0) { $pgReady = $true; Write-ColorOutput "[OK] PostgreSQL 运行中" "Green" }
    else { Write-ColorOutput "[!] PostgreSQL 未运行 (端口 $PG_PORT 无响应) - 将使用 SQLite" "Yellow" }
} catch {
    Write-ColorOutput "[!] PostgreSQL 未检测到 (pg_isready 不可用) - 将使用 SQLite" "Yellow"
}

$redisReady = $false
try {
    $redisCli = redis-cli -h localhost -p $REDIS_PORT ping 2>&1
    if ($redisCli -match "PONG") { $redisReady = $true; Write-ColorOutput "[OK] Redis 运行中" "Green" }
    else { Write-ColorOutput "[!] Redis 未运行 (端口 $REDIS_PORT 无响应) - 将使用内存缓存" "Yellow" }
} catch {
    Write-ColorOutput "[!] Redis 未检测到 - 将使用内存缓存" "Yellow"
}

$ollamaReady = $false
try {
    $ollamaResp = Invoke-RestMethod -Uri "http://localhost:$OLLAMA_PORT/api/tags" -TimeoutSec 3 -ErrorAction Stop
    $ollamaReady = $true
    $modelCount = ($ollamaResp.models | Measure-Object).Count
    Write-ColorOutput "[OK] Ollama 运行中 ($modelCount 个模型)" "Green"
} catch {
    Write-ColorOutput "[!] Ollama 未运行 (端口 $OLLAMA_PORT 无响应)" "Yellow"
    Write-ColorOutput "     LLM功能将不可用,启用规则引擎降级" "DarkGray"
}

if (-not $pgReady -or -not $redisReady) {
    Write-ColorOutput "`n[*] 提示: 可通过 Docker 启动 PostgreSQL 和 Redis:" "Cyan"
    Write-ColorOutput "    docker compose up -d postgres redis" "DarkGray"
}

Write-ColorOutput "`n[5/7] 启动后端服务..." "Yellow"
Write-ColorOutput "    启动 uvicorn 在端口 $BACKEND_PORT (单 worker)..." "DarkGray"

# Round 6: --workers 1 避免 SQLite 多进程锁;同时确保 logs 目录已建
$backendProc = Start-Process -FilePath "python" `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "$BACKEND_PORT", "--workers", "1" `
    -WorkingDirectory $PROJECT_ROOT `
    -RedirectStandardOutput "$PROJECT_ROOT\logs\backend.out.log" `
    -RedirectStandardError "$PROJECT_ROOT\logs\backend.err.log" `
    -NoNewWindow -PassThru -ErrorAction SilentlyContinue

if ($backendProc) {
    Write-ColorOutput "[OK] 后端进程已启动 (PID: $($backendProc.Id))" "Green"
} else {
    Write-ColorOutput "[!] 后端启动失败,请查看 logs/backend.err.log" "Red"
    exit 1
}

Start-Sleep -Seconds 3

Write-ColorOutput "`n[6/7] 等待健康检查..." "Yellow"
$maxWait = 60  # Round 6: 增加超时到 60s
$healthy = $false
for ($i = 1; $i -le $maxWait; $i++) {
    Write-Host "`r    等待中... ($i/$maxWait)s" -NoNewline
    try {
        $resp = Invoke-RestMethod -Uri "http://localhost:$BACKEND_PORT/api/_health_ping" -TimeoutSec 2 -ErrorAction Stop
        $healthy = $true
        Write-Host ""
        Write-ColorOutput "[OK] 后端健康检查通过!" "Green"
        break
    } catch {
        # 6 秒钟后检查启动错误报告
        if ($i -eq 6) {
            $errFile = Join-Path $PROJECT_ROOT "data\.startup_error"
            if (Test-Path $errFile) {
                Write-Host ""
                Write-ColorOutput "[FAIL] 检测到启动错误,详情:" "Red"
                Get-Content $errFile -Raw | Out-Host
            }
        }
        Start-Sleep -Seconds 1
    }
}
if (-not $healthy) {
    Write-Host ""
    Write-ColorOutput "[WARN] 健康检查超时,后端可能仍在启动中" "Yellow"
    Write-ColorOutput "       手动访问: http://localhost:$BACKEND_PORT/api/_startup_error" "DarkGray"
    Write-ColorOutput "       日志: $PROJECT_ROOT\logs\backend.err.log" "DarkGray"
}

Write-ColorOutput "`n[7/7] 启动完成!" "Green"
Write-ColorOutput "`n$( '-' * 50 )" "Cyan"
Write-ColorOutput "  API文档:   http://localhost:$BACKEND_PORT/api/docs" "White"
Write-ColorOutput "  ReDoc:     http://localhost:$BACKEND_PORT/api/redoc" "White"
Write-ColorOutput "  健康检查: http://localhost:$BACKEND_PORT/api/v1/health/" "White"
Write-ColorOutput "  登录口令:  见 DEFAULT_ADMIN_PASSWORD 或 data/.generated_admin_password" "White"
Write-ColorOutput "$( '-' * 50 )`n" "Cyan"

if (-not $SkipBrowser -and $healthy) {
    Write-ColorOutput "正在打开浏览器..." "DarkGray"
    Start-Process "http://localhost:$BACKEND_PORT/api/docs"
}

Write-ColorOutput "`n按 Ctrl+C 停止后端服务" "DarkGray"
Write-ColorOutput "进程 PID: $($backendProc.Id) - 用 taskkill /PID $($backendProc.Id) /F 停止" "DarkGray"

# 保持脚本运行,直到后端停止
try {
    while (-not $backendProc.HasExited) {
        Start-Sleep -Seconds 2
    }
} finally {
    if (-not $backendProc.HasExited) {
        Write-ColorOutput "`n正在停止后端..." "Yellow"
        Stop-Process -Id $backendProc.Id -Force -ErrorAction SilentlyContinue
    }
    Write-ColorOutput "后端已停止" "Green"
}
