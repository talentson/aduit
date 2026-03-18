@echo off

REM 审计系统启动脚本
REM 提供多种启动选项

echo ====================
echo 审计问题智能分析系统
echo ====================
echo.
echo 请选择启动模式:
echo 1. 完整模式 (需要Python环境和依赖)
echo 2. 演示模式 (直接打开HTML界面)
echo 3. 简易服务器模式 (使用Python标准库)
echo 4. 配置环境 (安装依赖)
echo 5. 退出
echo.

set /p choice=请输入选项编号: 

if "%choice%"=="1" goto full_mode
if "%choice%"=="2" goto demo_mode
if "%choice%"=="3" goto simple_server
if "%choice%"=="4" goto setup_env
if "%choice%"=="5" goto exit

:full_mode
echo 启动完整模式...
echo 正在检查Python环境...
py -3.12 --version 2>nul || C:\Users\talen\AppData\Local\Programs\Python\Python312\python.exe --version 2>nul
if %errorlevel% neq 0 (
    echo 错误: 未找到Python环境
    echo 请先安装Python 3.8或更高版本
    pause
    goto menu
)

echo 正在启动FastAPI服务...
py -3.12 main.py
pause
goto menu

:demo_mode
echo 启动演示模式...
echo 正在打开演示界面...
start "" "demo.html"
pause
goto menu

:simple_server
echo 启动简易服务器模式...
echo 正在启动HTTP服务器...
py -3.12 simple_server.py
pause
goto menu

:setup_env
echo 配置环境...
echo 注意: 建议使用 Python 3.12 运行本系统
echo 正在尝试安装依赖...
py -3.12 -m pip install -r requirements.txt
pause
goto menu

:exit
echo 退出系统...
exit

:menu
echo.
echo 按任意键返回菜单...
pause >nul
echo.
goto start

:start
echo ====================
echo 审计问题智能分析系统
echo ====================
echo.
echo 请选择启动模式:
echo 1. 完整模式 (需要Python环境和依赖)
echo 2. 演示模式 (直接打开HTML界面)
echo 3. 简易服务器模式 (使用Python标准库)
echo 4. 配置环境 (安装依赖)
echo 5. 退出
echo.

set /p choice=请输入选项编号: 

if "%choice%"=="1" goto full_mode
if "%choice%"=="2" goto demo_mode
if "%choice%"=="3" goto simple_server
if "%choice%"=="4" goto setup_env
if "%choice%"=="5" goto exit
