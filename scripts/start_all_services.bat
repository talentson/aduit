@echo off
REM ==============================================================================
REM 审计工作平台 v4.0.0 - 完整服务启动脚本 (Windows)
REM ==============================================================================
REM 功能：
REM   1. 环境检查（Python版本、依赖包）
REM   2. 配置文件检查和初始化
REM   3. 数据库初始化
REM   4. 服务依赖检查（Redis、Ollama）
REM   5. 健康检查
REM   6. 服务启动
REM   7. 日志监控
REM
REM 使用方法：
REM   start_all_services.bat              # 启动所有服务
REM   start_all_services.bat --dev         # 开发模式启动
REM   start_all_services.bat --prod       # 生产模式启动
REM   start_all_services.bat --check      # 仅检查环境
REM   start_all_services.bat --help        # 显示帮助
REM ==============================================================================

setlocal enabledelayedexpansion

REM 配置
set "SCRIPT_DIR=%~dp0"
set "PROJECT_ROOT=%SCRIPT_DIR:~0,-1%"
set "VENV_DIR=%PROJECT_ROOT%\venv"
set "LOG_DIR=%PROJECT_ROOT%\logs"
set "PID_FILE=%PROJECT_ROOT%\.service.pid"
set "MODE=production"

REM 解析命令行参数
set "CHECK_ONLY=false"
:parse_args
if "%~1"=="" goto done_parsing
if /i "%~1"=="--dev" (
    set "MODE=development"
    shift
    goto parse_args
)
if /i "%~1"=="--prod" (
    set "MODE=production"
    shift
    goto parse_args
)
if /i "%~1"=="--check" (
    set "CHECK_ONLY=true"
    shift
    goto parse_args
)
if /i "%~1"=="--help" (
    goto show_help
)
if /i "%~1"=="-h" (
    goto show_help
)
shift
goto parse_args

:done_parsing

REM ==============================================================================
REM 辅助函数
REM ==============================================================================

:show_help
echo ==============================================================================
echo   审计工作平台 - 完整服务启动脚本 (Windows)
echo ==============================================================================
echo.
echo 用法:
echo     start_all_services.bat [选项]
echo.
echo 选项:
echo     --dev        开发模式启动（启用调试，详细日志）
echo     --prod       生产模式启动（禁用调试，性能优化）
echo     --check      仅检查环境，不启动服务
echo     --help, -h   显示此帮助信息
echo.
echo 示例:
echo     start_all_services.bat              # 默认生产模式启动
echo     start_all_services.bat --dev         # 开发模式启动
echo     start_all_services.bat --check      # 检查环境
echo.
echo 环境要求:
echo     - Python 3.12+
echo     - Redis (可选，用于缓存)
echo     - Ollama (可选，用于本地LLM)
echo.
goto :eof

:log_info
echo [INFO] %~1
goto :eof

:log_success
echo [OK] %~1
goto :eof

:log_warning
echo [WARN] %~1
goto :eof

:log_error
echo [ERROR] %~1
goto :eof

:log_header
echo.
echo ============================================================
echo   %~1
echo ============================================================
goto :eof

REM ==============================================================================
REM 环境检查函数
REM ==============================================================================

:check_python_version
call :log_info "检查Python版本..."

python --version >nul 2>&1
if %errorlevel% neq 0 (
    call :log_error "Python 3 未安装"
    exit /b 1
)

for /f "tokens=2" %%i in ('python --version 2^>^&1') do set PYTHON_VERSION=%%i

REM 简单版本检查
echo %PYTHON_VERSION% | findstr /r "3\.[1-9][2-9]" >nul
if %errorlevel% equ 0 (
    call :log_success "Python 版本: %PYTHON_VERSION%"
    exit /b 0
) else (
    call :log_error "Python 版本不满足要求: %PYTHON_VERSION% (需要 3.12+)"
    exit /b 1
)

:check_virtualenv
call :log_info "检查Python虚拟环境..."

if not exist "%VENV_DIR%" (
    call :log_warning "虚拟环境不存在，正在创建..."
    python -m venv "%VENV_DIR%"
    if %errorlevel% neq 0 (
        call :log_error "虚拟环境创建失败"
        exit /b 1
    )
    call :log_success "虚拟环境创建成功"
) else (
    call :log_success "虚拟环境已存在"
)

REM 激活虚拟环境
call "%VENV_DIR%\Scripts\activate.bat"

REM 升级pip
pip install --upgrade pip >nul 2>&1
call :log_success "虚拟环境已激活"
exit /b 0

:check_dependencies
call :log_info "检查Python依赖..."

if not exist "%PROJECT_ROOT%\requirements.txt" (
    call :log_error "requirements.txt 文件不存在"
    exit /b 1
)

REM 安装依赖
pip install -r "%PROJECT_ROOT%\requirements.txt" >nul 2>&1

if %errorlevel% equ 0 (
    call :log_success "所有依赖已安装"
    exit /b 0
) else (
    call :log_error "依赖安装失败"
    exit /b 1
)

:check_env_file
call :log_info "检查环境配置文件..."

set "ENV_FILE=%PROJECT_ROOT%\.env"
set "ENV_EXAMPLE=%PROJECT_ROOT%\.env.example"

if not exist "%ENV_FILE%" (
    if exist "%ENV_EXAMPLE%" (
        call :log_warning ".env 文件不存在，从模板创建..."
        copy "%ENV_EXAMPLE%" "%ENV_FILE%" >nul
        call :log_success ".env 文件已创建"
        
        REM 生成安全密钥
        call :log_info "生成安全密钥..."
        for /f %%i in ('python -c "import secrets; print(secrets.token_urlsafe(32))"') do set SECRET_KEY=%%i
        for /f %%i in ('python -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())"') do set AES_KEY=%%i
        for /f %%i in ('python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"') do set FERNET_KEY=%%i
        
        REM 更新.env文件
        powershell -Command "(Get-Content '%ENV_FILE%') -replace '^SECRET_KEY=.*', 'SECRET_KEY=%SECRET_KEY%' | Set-Content '%ENV_FILE%'"
        powershell -Command "(Get-Content '%ENV_FILE%') -replace '^AES_ENCRYPTION_KEY=.*', 'AES_ENCRYPTION_KEY=%AES_KEY%' | Set-Content '%ENV_FILE%'"
        powershell -Command "(Get-Content '%ENV_FILE%') -replace '^FERNET_KEY=.*', 'FERNET_KEY=%FERNET_KEY%' | Set-Content '%ENV_FILE%'"
        
        call :log_success "安全密钥已生成"
    ) else (
        call :log_error ".env.example 文件不存在"
        exit /b 1
    )
) else (
    call :log_success ".env 配置文件已存在"
)

REM 检查关键配置
findstr /C:"SECRET_KEY=your-super-secret-key-change-in-production" "%ENV_FILE%" >nul
if %errorlevel% equ 0 (
    call :log_warning "警告: 使用默认的SECRET_KEY，生产环境请修改！"
)

exit /b 0

:check_redis
call :log_info "检查Redis服务..."

where redis-cli >nul 2>&1
if %errorlevel% equ 0 (
    redis-cli ping >nul 2>&1
    if %errorlevel% equ 0 (
        call :log_success "Redis服务运行正常"
    ) else (
        call :log_warning "Redis服务未运行（可选，用于缓存）"
    )
) else (
    call :log_warning "Redis未安装（可选，用于缓存）"
)
exit /b 0

:check_ollama
call :log_info "检查Ollama服务..."

where ollama >nul 2>&1
if %errorlevel% equ 0 (
    curl -s http://localhost:11434/api/tags >nul 2>&1
    if %errorlevel% equ 0 (
        call :log_success "Ollama服务运行正常"
        REM 检查模型（略）
    ) else (
        call :log_warning "Ollama服务未运行（可选，用于本地LLM）"
    )
) else (
    call :log_warning "Ollama未安装（可选，用于本地LLM）"
)
exit /b 0

:check_directories
call :log_info "检查并创建必要目录..."

set "DIRS=logs uploads data models app\data\evolution\training_data test_reports"

for %%d in (%DIRS%) do (
    if not exist "%PROJECT_ROOT%\%%d" (
        mkdir "%PROJECT_ROOT%\%%d"
        call :log_success "创建目录: %%d"
    )
)

exit /b 0

REM ==============================================================================
REM 数据库初始化函数
REM ==============================================================================

:initialize_database
call :log_info "初始化数据库..."

if exist "%PROJECT_ROOT%\init_database.py" (
    python "%PROJECT_ROOT%\init_database.py" >nul 2>&1
    if %errorlevel% equ 0 (
        call :log_success "数据库初始化成功"
        exit /b 0
    ) else (
        call :log_error "数据库初始化失败"
        exit /b 1
    )
) else (
    call :log_warning "init_database.py 不存在，跳过数据库初始化"
    exit /b 0
)

REM ==============================================================================
REM 健康检查函数
REM ==============================================================================

:health_check
set "PORT=%~1"
set "MAX_ATTEMPTS=30"
set "ATTEMPT=1"

call :log_info "等待服务启动..."

:health_loop
if %ATTEMPT% gtr %MAX_ATTEMPTS% (
    call :log_error "服务启动超时"
    exit /b 1
)

curl -s http://localhost:%PORT%/health >nul 2>&1
if %errorlevel% equ 0 (
    call :log_success "服务启动成功！"
    exit /b 0
)

echo | set /p="."
timeout /t 2 >nul
set /a ATTEMPT+=1
goto health_loop

REM ==============================================================================
REM 服务启动函数
REM ==============================================================================

:start_service
call :log_header "启动审计工作平台服务"

REM 读取环境变量
for /f "tokens=1,2 delims==" %%a in ('type "%PROJECT_ROOT%\.env" ^| findstr /v "^#"') do (
    set %%a=%%b
)

set "PORT=%PORT%"
if "%PORT%"=="" set "PORT=8080"

REM 检查端口（Windows）
netstat -ano | findstr ":%PORT%" | findstr "LISTENING" >nul
if %errorlevel% equ 0 (
    call :log_error "端口 %PORT% 已被占用"
    call :log_info "请检查并关闭占用该端口的进程，或修改 .env 中的 PORT 配置"
    exit /b 1
)

call :log_info "服务端口: %PORT%"
call :log_info "运行模式: %MODE%"

REM 设置环境变量
set "PYTHONPATH=%PROJECT_ROOT%"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONUNBUFFERED=1"

if "%MODE%"=="development" (
    set "DEBUG_MODE=true"
    set "LOG_LEVEL=DEBUG"
) else (
    set "DEBUG_MODE=false"
    set "LOG_LEVEL=INFO"
)

REM 启动服务
call :log_info "正在启动服务..."

REM 使用start在后台启动服务
start /b python "%PROJECT_ROOT%\app\main.py" > "%LOG_DIR%\service.log" 2>&1

REM 保存PID
timeout /t 2 >nul
for /f "tokens=2" %%a in ('tasklist /fi "imagename eq python.exe" /fo csv ^| findstr /v "PID"') do (
    set SERVICE_PID=%%~a
)
echo %SERVICE_PID% > "%PID_FILE%"

call :log_success "服务已启动 (PID: %SERVICE_PID%)"
call :log_info "日志文件: %LOG_DIR%\service.log"

REM 健康检查
call :health_check %PORT%

if %errorlevel% equ 0 (
    call :log_success "========================================"
    call :log_success "服务已就绪！"
    call :log_success "========================================"
    call :log_info "访问地址: http://localhost:%PORT%"
    call :log_info "API文档: http://localhost:%PORT%/docs"
    call :log_info "健康检查: http://localhost:%PORT%/health"
    
    REM 尝试打开浏览器
    start http://localhost:%PORT%
    
    exit /b 0
) else (
    call :log_error "服务启动失败，请检查日志: %LOG_DIR%\service.log"
    call :stop_service
    exit /b 1
)

:stop_service
if exist "%PID_FILE%" (
    for /f %%i in ('type "%PID_FILE%"') do set PID=%%i
    tasklist /fi "PID eq %PID%" | findstr "python.exe" >nul
    if %errorlevel% equ 0 (
        call :log_info "正在停止服务 (PID: %PID%)..."
        taskkill /PID %PID% /F >nul 2>&1
        del "%PID_FILE%"
        call :log_success "服务已停止"
    ) else (
        call :log_warning "服务进程不存在"
        del "%PID_FILE%" >nul 2>&1
    )
) else (
    call :log_warning "未找到服务PID文件"
)
exit /b 0

REM ==============================================================================
REM 主函数
REM ==============================================================================

:main
call :log_header "审计工作平台 v4.0.0 - 服务启动检查"

REM 环境检查
call :log_header "第1步: 环境检查"

call :check_python_version
if %errorlevel% neq 0 exit /b 1

call :check_virtualenv
if %errorlevel% neq 0 exit /b 1

call :check_dependencies
if %errorlevel% neq 0 exit /b 1

call :check_env_file
if %errorlevel% neq 0 exit /b 1

call :check_directories
call :check_redis
call :check_ollama

REM 如果只是检查环境，到此结束
if "%CHECK_ONLY%"=="true" (
    call :log_header "环境检查完成"
    call :log_success "所有检查通过，环境已就绪！"
    exit /b 0
)

REM 数据库初始化
call :log_header "第2步: 数据库初始化"
call :initialize_database
if %errorlevel% neq 0 exit /b 1

REM 启动服务
call :log_header "第3步: 启动服务"

REM 检查是否已有服务运行
if exist "%PID_FILE%" (
    call :log_warning "检测到已有服务在运行"
    set /p REPLY="是否停止现有服务并重新启动？(y/n): "
    if /i "%REPLY%"=="y" (
        call :stop_service
    ) else (
        call :log_info "取消启动"
        exit /b 0
    )
)

call :start_service
if %errorlevel% neq 0 exit /b 1

call :log_info ""
call :log_info "按 Ctrl+C 停止服务"
call :log_info "或运行: stop_service.bat"

REM 监控日志
goto :eof

REM 运行主函数
call :main

pause
