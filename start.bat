@echo off
chcp 65001 >nul
REM 2026-10-25 D4: 中文控制台默认 cp936 会把本文件的 UTF-8 注释解成垃圾，垃圾字节里的 ) 会提前闭合 if 块并把剩下的文字当命令执行 => 先切 UTF-8
REM ==============================================================================
REM 审计系统 v8 - 统一启动脚本 (Windows)
REM ==============================================================================
REM 此脚本是 Windows 平台的唯一推荐启动入口。
REM 只有 dev_start.bat 自己标了 deprecated；start_all_services.bat **今天仍在真跑 pip install**
REM （:159 与 :172 两行，都带 >nul 2>&1），它没有标废弃，本脚本也不代表它已被取代 —— 见 KNOWN_GAPS 候选 F-13。
REM
REM 功能:
REM   1. 检查 .env 文件 (不存在则从 .env.example 复制)
REM   2. 检查 Python 虚拟环境
REM   3. 安装依赖 (如需要)
REM   4. 启动后端服务 (端口 8000)
REM   5. 等待后端就绪
REM   6. 启动前端开发服务器 (端口 5173, 与 frontend/vite.config.ts 的 server.port 同源)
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
echo   前端: http://localhost:5173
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

REM ===== 2. Python 虚拟环境（.venv 优先、venv 兼容老说明；两处都没有就响亮失败）=====
REM 这里过去是"找不到 venv\ 就退去用系统 Python"，然后第 3 步把 pip 打进那个全局解释器。
REM 本机实测（HUSH Task 8, R-H32）：本仓的 venv 名是 .venv，`venv` 根本不存在 ⇒ 每次必走那条降级；
REM 而 PATH 上的 python 是没装依赖的裸 3.13，`chromadb>=0.4,<0.5` 在 cp312/Windows 无 wheel
REM （KNOWN_GAPS N64），那次 `pip install -r requirements.txt` 大概率中途报错，
REM 留下一个被动过手的**全局**环境 —— 而这台机器上跑着别的 Python 项目。
REM 现在：两处都没有 = 不启动，打印给人照抄的创建命令，绝不动全局解释器。
set "VENV_DIR="
if exist ".venv\Scripts\activate.bat" set "VENV_DIR=.venv"
if not defined VENV_DIR if exist "venv\Scripts\activate.bat" set "VENV_DIR=venv"
if not defined VENV_DIR (
    echo [ERROR] 找不到 Python 虚拟环境: 本目录既没有 .venv 也没有 venv
    echo [ERROR] 本脚本不会改用系统 Python, 那会把依赖装进全局解释器
    echo [INFO] 创建: python -m venv .venv
    echo [INFO] 装依赖: .venv\Scripts\python.exe -m pip install -r requirements.txt
    exit /b 1
)
call "%VENV_DIR%\Scripts\activate.bat"
set "PY=%VENV_DIR%\Scripts\python.exe"
echo [OK] Python 虚拟环境已激活: %VENV_DIR%

REM ===== 3. Python 依赖（只检查，不代装）=====
REM 不代装是同一条口径的第二半：过去这里对"当前 PATH 上那个 python"直接 pip install。
REM 现在虚拟环境已经在上面保证存在，缺依赖就报出**该由谁执行哪一行**，由人决定。
if exist "requirements.txt" (
    "%PY%" -c "import fastapi" >nul 2>&1
    if !errorlevel! neq 0 (
        echo [ERROR] 虚拟环境 %VENV_DIR% 里没有依赖（import fastapi 失败）
        echo [ERROR] 本脚本不替你执行 pip, 请照抄下面这一行执行一次再重跑:
        echo [INFO] .venv\Scripts\python.exe -m pip install -r requirements.txt
        exit /b 1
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
echo [INFO] 启动前端开发服务器 (端口 5173)...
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
curl -s http://localhost:5173 >nul 2>&1
if !errorlevel! neq 0 goto wait_frontend
:skip_frontend_wait

echo.
echo ============================================================
echo   所有服务已启动!
echo ============================================================
echo   前端: http://localhost:5173
echo   后端: http://localhost:8000
echo   API 文档: http://localhost:8000/api/docs
echo.
echo   默认账户: admin / 口令不在这里打印 —— 见 docs\OPERATIONS.md §0（开发态读
echo             data\.generated_admin_password，或由 DEFAULT_ADMIN_PASSWORD 环境变量显式给）
echo.
echo   关闭此窗口不会停止服务
echo   停止服务: taskkill /F /FI "WINDOWTITLE eq 审计系统-*"
echo ============================================================

REM 打开浏览器
timeout /t 3 >nul
start http://localhost:5173

endlocal
