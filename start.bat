@echo off
echo ======================================
echo    Audit System Launcher
echo ======================================
echo.
echo System environment checking...
cd /d "%~dp0"

set PYTHON=C:\Users\talen\AppData\Local\Programs\Python\Python312\python.exe
echo Trying to start service...
start "" cmd /k "%PYTHON% -m uvicorn main:app --host 127.0.0.1 --port 8000"
timeout /t 5 /nobreak >nul

echo.
echo Opening demo page...
start "" "%~dp0demo.html"
echo.
echo Operation completed!
echo 1. Service has been started, please visit: http://127.0.0.1:8000
echo 2. Demo page has been opened, you can view system features directly
echo.
pause