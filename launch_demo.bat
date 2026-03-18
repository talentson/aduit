@echo off
echo ======================================
echo    Audit System Demo Launcher
echo ======================================
echo.
echo Opening demo page...
start "" "%~dp0demo.html"
echo.
echo Demo page has been opened!
echo You can now view the system features directly.
echo.
echo Note: Full functionality requires Python environment and dependencies.
echo To use the complete system, please install dependencies:
echo pip install -r requirements.txt
echo.
pause