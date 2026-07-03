@echo off
echo ===================================
echo  Visitor Management System
echo ===================================
echo.

cd /d "%~dp0"

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH
    echo Please install Python 3.8+ from https://python.org
    pause
    exit /b 1
)

:: Install dependencies
echo Installing Python dependencies...
python -m pip install flask flask-cors --quiet

:: Start server
echo.
echo Starting VMS server...
echo Open your browser at: http://localhost:5000
echo.
echo Default Login Credentials:
echo   Admin:        admin / admin123
echo   Security:     security1 / admin123
echo   Employee:     john.doe / admin123
echo.
echo Press Ctrl+C to stop the server
echo.

cd backend
python app.py

pause
