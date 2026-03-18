@echo off
cd /d "%~dp0"
echo Starting Audit System...
set PYTHON=C:\Users\talen\AppData\Local\Programs\Python\Python312\python.exe
%PYTHON% -m http.server 8000
pause
