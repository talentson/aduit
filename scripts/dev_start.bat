@echo off
chcp 65001 >nul
REM 2026-10-25 D4: 中文控制台默认 cp936 会把本文件的 UTF-8 注释解成垃圾，垃圾字节里的 ) 会提前闭合 if 块并把剩下的文字当命令执行 => 先切 UTF-8
REM ==============================================================================
REM [DEPRECATED] 审计系统 - 开发启动脚本 (Windows)
REM ==============================================================================
REM 此脚本已废弃,请使用项目根目录的 start.bat
REM 此脚本保留仅为向后兼容,将随下个版本删除
REM ==============================================================================
REM 推荐用法: cd 项目根目录后运行 start.bat
REM ==============================================================================

setlocal enabledelayedexpansion

set "PROJECT_ROOT=%~dp0.."
cd /d "%PROJECT_ROOT%"

echo ============================================================
echo   审计系统 v6 - 开发模式启动
echo ============================================================
echo.
echo 后端: http://localhost:8000
echo 前端: http://localhost:8080
echo API文档: http://localhost:8000/api/docs
echo 健康检查: http://localhost:8000/api/_health_ping
echo.

REM 检查 .env 文件
if not exist ".env" (
    echo [WARN] .env 文件不存在，从 .env.example 复制...
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo [OK] .env 已创建，请编辑配置 API Key 等
    ) else (
        echo [WARN] .env.example 也不存在，使用默认配置
    )
)

REM 检查 Python 虚拟环境
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
    echo [OK] Python 虚拟环境已激活
) else (
    echo [WARN] 虚拟环境不存在，使用系统 Python
)

REM 检查前端依赖
if not exist "frontend\node_modules" (
    echo [INFO] 安装前端依赖...
    cd frontend
    call npm install
    cd ..
)

REM 创建必要目录
if not exist "data" mkdir data
if not exist "output" mkdir output
if not exist "logs" mkdir logs

echo.
echo [INFO] 启动后端服务...
start "审计系统-后端" cmd /c "python -m app.main >> logs\backend.log 2>&1"

REM 等待后端启动
echo [INFO] 等待后端启动...
:wait_backend
timeout /t 2 >nul
curl -s http://localhost:8000/api/_health_ping >nul 2>&1
if %errorlevel% neq 0 (
    goto wait_backend
)
echo [OK] 后端已就绪

echo [INFO] 启动前端开发服务器...
start "审计系统-前端" cmd /c "cd frontend && npm run dev"

echo.
echo ============================================================
echo   所有服务已启动!
echo   前端: http://localhost:8080
echo   后端: http://localhost:8000/api/docs
echo ============================================================
echo   关闭此窗口不会停止服务，请手动关闭各窗口
echo   或运行: taskkill /F /FI "WINDOWTITLE eq 审计系统-*"
echo ============================================================

REM 打开浏览器
timeout /t 3 >nul
start http://localhost:8080

endlocal
