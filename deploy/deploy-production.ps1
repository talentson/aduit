# 生产环境部署脚本
# 用途: 构建前端并准备部署到Nginx

$ErrorActionPreference = "Stop"

$projectRoot = "C:\Users\talen\Documents\opencode\audit_system"
$frontendDist = "$projectRoot\frontend\dist"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "审计系统 - 生产环境部署准备" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

# 1. 检查后端服务是否在4080端口运行
Write-Host "`n[1/4] 检查后端服务..." -ForegroundColor Yellow
$backendRunning = Get-NetTCPConnection -LocalPort 4080 -ErrorAction SilentlyContinue
if ($backendRunning) {
    Write-Host "  ✓ 后端服务已在4080端口运行" -ForegroundColor Green
} else {
    Write-Host "  ⚠ 后端服务未启动，请先运行: python -m uvicorn app.main:app --port 4080" -ForegroundColor Red
}

# 2. 构建前端
Write-Host "`n[2/4] 构建前端..." -ForegroundColor Yellow
Set-Location "$projectRoot\frontend"
npm run build
if ($LASTEXITCODE -ne 0) {
    Write-Host "  ✗ 前端构建失败!" -ForegroundColor Red
    exit 1
}
Write-Host "  ✓ 前端构建完成" -ForegroundColor Green

# 3. 复制静态文件到部署目录
Write-Host "`n[3/4] 准备部署文件..." -ForegroundColor Yellow
$deployDir = "$projectRoot\deploy\www"
if (-not (Test-Path $deployDir)) {
    New-Item -ItemType Directory -Path $deployDir -Force | Out-Null
}
Copy-Item -Path "$frontendDist\*" -Destination $deployDir -Recurse -Force
Write-Host "  ✓ 静态文件已复制到 deploy/www" -ForegroundColor Green

# 4. Nginx配置检查
Write-Host "`n[4/4] Nginx配置检查..." -ForegroundColor Yellow
$nginxConf = "$projectRoot\deploy\nginx\audit-system.conf"
if (Test-Path $nginxConf) {
    Write-Host "  ✓ Nginx配置文件已就绪: $nginxConf" -ForegroundColor Green
    Write-Host "`n部署步骤:" -ForegroundColor Cyan
    Write-Host "  1. 将 deploy/nginx/audit-system.conf 复制到 Nginx配置目录" -ForegroundColor White
    Write-Host "     例如: copy audit-system.conf C:\nginx\conf\" -ForegroundColor White
    Write-Host "  2. 将 deploy/www 目录内容部署到 /var/www/audit-system/dist" -ForegroundColor White
    Write-Host "  3. 重启Nginx服务" -ForegroundColor White
    Write-Host "  4. 访问 http://localhost:4080" -ForegroundColor White
} else {
    Write-Host "  ✗ Nginx配置文件不存在!" -ForegroundColor Red
}

Write-Host "`n========================================" -ForegroundColor Cyan
Write-Host "部署准备完成!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
