@echo off
REM ==============================================================================
REM 审计工作平台 v4.0.0 - 停止服务脚本 (Windows)
REM ==============================================================================

set "SCRIPT_DIR=%~dp0"
set "PROJECT_ROOT=%SCRIPT_DIR:~0,-1%"
set "PID_FILE=%PROJECT_ROOT%\.service.pid"

echo.
echo ==========================================
echo   停止审计工作平台服务
echo ==========================================
echo.

if not exist "%PID_FILE%" (
    echo [WARN] 未找到服务PID文件
    echo [INFO] 服务可能未运行
    exit /b 0
)

for /f %%i in ('type "%PID_FILE%"') do set PID=%%i

tasklist /fi "PID eq %PID%" | findstr "python.exe" >nul
if %errorlevel% equ 0 (
    echo [INFO] 正在停止服务 (PID: %PID%)...
    
    REM 尝试优雅停止
    taskkill /PID %PID% /F >nul 2>&1
    
    REM 等待进程结束
    timeout /t 2 >nul
    
    tasklist /fi "PID eq %PID%" | findstr "python.exe" >nul
    if %errorlevel% neq 0 (
        echo [OK] 服务已停止
        del "%PID_FILE%"
    ) else (
        echo [WARN] 服务未响应，强制终止...
        taskkill /PID %PID% /F >nul 2>&1
        del "%PID_FILE%"
        echo [OK] 服务已强制停止
    )
) else (
    echo [WARN] 服务进程不存在
    del "%PID_FILE%" >nul 2>&1
)

echo.
echo [OK] 服务已完全停止
pause
