@echo off
REM ==============================================================================
REM 审计系统 v8 - 统一启动脚本 (Windows)
REM ==============================================================================
REM 此脚本是 Windows 平台的唯一推荐启动入口。
REM 旧脚本 (dev_start.bat, start_all_services.bat) 已标记为 deprecated。
REM
REM 功能:
REM   1. 检查 .env 文件 (不存在则从 .env.example 复制)
REM   2. 检查 Python 虚拟环境
REM   3. 安装依赖 (如需要)
REM   4. 启动后端服务 (端口 8000)
REM   5. 等待后端就绪
REM   6. 启动前端开发服务器 (端口 8080)
REM   7. 打开浏览器
REM ==============================================================================

setlocal enabledelayedexpansion

set "PROJECT_ROOT=%~dp0"
cd /d "%PROJECT_ROOT%"

echo ============================================================
echo   审计系统 v8 - 一键启动
echo ============================================================
echo.
echo   后端: http://localhost:8000
echo   前端: http://localhost:8080
echo   API 文档: http://localhost:8000/api/docs
echo   健康检查: http://localhost:8000/api/_health_ping
echo.

REM ===== 1. .env 文件检查 =====
if not exist ".env" (
    echo [INFO] .env 文件不存在, 从 .env.example 复制...
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo [OK] .env 已创建, 请根据需要修改配置
    ) else (
        echo [WARN] .env.example 也不存在, 使用默认配置
    )
) else (
    echo [OK] .env 已存在
)

REM ===== 2. Python 虚拟环境 =====
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
    echo [OK] Python 虚拟环境已激活
) else (
    echo [WARN] 虚拟环境不存在, 使用系统 Python
    echo [INFO] 如需创建虚拟环境: python -m venv venv
)

REM ===== 3. Python 依赖 =====
if exist "requirements.txt" (
    python -c "import fastapi" >nul 2>&1
    if !errorlevel! neq 0 (
        echo [INFO] 安装 Python 依赖 (首次启动)...
        pip install -r requirements.txt
        if !errorlevel! neq 0 (
            echo [ERROR] 依赖安装失败, 请检查网络或 Python 版本
            exit /b 1
        )
        echo [OK] Python 依赖已安装
    ) else (
        echo [OK] Python 依赖已就绪
    )
)

REM ===== 4. 前端依赖 =====
if exist "frontend\package.json" (
    if not exist "frontend\node_modules" (
        echo [INFO] 安装前端依赖 (首次启动)...
        cd frontend
        call npm install
        if !errorlevel! neq 0 (
            echo [ERROR] 前端依赖安装失败
            cd ..
            exit /b 1
        )
        cd ..
        echo [OK] 前端依赖已安装
    ) else (
        echo [OK] 前端依赖已就绪
    )
)

REM ===== 5. 必要目录 =====
if not exist "data" mkdir data
if not exist "output" mkdir output
if not exist "logs" mkdir logs
if not exist "frontend\dist" mkdir frontend\dist

echo.

REM ===== 6. 启动后端 =====
echo [INFO] 启动后端服务 (端口 8000)...
start "审计系统-后端" cmd /c "python -m app.main >> logs\backend.log 2>&1"

REM 等待后端就绪 (最多 60 秒)
echo [INFO] 等待后端就绪...
set /a WAIT_COUNT=0
:wait_backend
set /a WAIT_COUNT+=1
if !WAIT_COUNT! gtr 30 (
    echo [ERROR] 后端启动超时 (60秒)
    echo [INFO] 请查看日志: logs\backend.log
    exit /b 1
)
timeout /t 2 >nul
curl -s http://localhost:8000/api/_health_ping >nul 2>&1
if !errorlevel! neq 0 goto wait_backend
echo [OK] 后端已就绪

REM ===== 7. 启动前端 =====
echo.
echo [INFO] 启动前端开发服务器 (端口 8080)...
start "审计系统-前端" cmd /c "cd frontend && npm run dev"

REM 等待前端
echo [INFO] 等待前端启动...
set /a FE_WAIT=0
:wait_frontend
set /a FE_WAIT+=1
if !FE_WAIT! gtr 15 (
    echo [WARN] 前端启动超时, 请手动检查
    goto skip_frontend_wait
)
timeout /t 2 >nul
curl -s http://localhost:8080 >nul 2>&1
if !errorlevel! neq 0 goto wait_frontend
:skip_frontend_wait

echo.
echo ============================================================
echo   所有服务已启动!
echo ============================================================
echo   前端: http://localhost:8080
echo   后端: http://localhost:8000
echo   API 文档: http://localhost:8000/api/docs
echo.
echo   默认账户: admin / Audit@2026!
echo.
echo   关闭此窗口不会停止服务
echo   停止服务: taskkill /F /FI "WINDOWTITLE eq 审计系统-*"
echo ============================================================

REM 打开浏览器
timeout /t 3 >nul
start http://localhost:8080

endlocal
