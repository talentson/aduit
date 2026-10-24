@echo off
chcp 65001 >nul
REM 2026-10-25 D4: 中文控制台默认 cp936 会把本文件的 UTF-8 注释解成垃圾，垃圾字节里的 ) 会提前闭合 if 块并把剩下的文字当命令执行 => 先切 UTF-8
echo ========================================
echo 启动Redis服务
echo ========================================
echo.

REM 检查Redis是否已安装
where redis-server >nul 2>&1
if %errorlevel% equ 0 (
    echo [OK] Redis已安装，正在启动...
    start "Redis Server" redis-server --maxmemory 2gb --maxmemory-policy allkeys-lru
    echo [OK] Redis服务已启动
    echo.
    echo Redis配置:
    echo   - 端口: 6379
    echo   - 最大内存: 2GB
    echo   - 淘汰策略: allkeys-lru
) else (
    echo [WARN] Redis未安装
    echo.
    echo 请选择安装方式:
    echo 1. 使用Docker: docker run -d -p 6379:6379 redis:7-alpine
    echo 2. 下载Windows版本: https://github.com/microsoftarchive/redis/releases
    echo 3. 使用WSL: wsl安装Redis
)

echo.
echo ========================================
pause
