@echo off
echo ======================================
echo    审计系统启动器
echo ======================================
echo.
echo 系统环境检测中...
cd /d "%~dp0"

echo 尝试启动服务...
start "" cmd /k "python -m uvicorn main:app --host 127.0.0.1 --port 8000"
timeout /t 5 /nobreak >nul

echo.
echo 正在打开演示页面...
start "" "%~dp0demo.html"
echo.
echo 操作完成！
echo 1. 服务已尝试启动，请在浏览器中访问: http://127.0.0.1:8000
2. 演示页面已打开，可直接查看系统功能
echo.
pause
