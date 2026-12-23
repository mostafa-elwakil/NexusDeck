@echo off
REM NexusDeck Simulator - One-Click Launcher for Windows
REM Starts the companion server in desktop mode (native window, no browser tab)

echo ========================================
echo NexusDeck Studio Launcher
echo ========================================
echo.

REM Check if Python is installed
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: Python is not installed or not in PATH
    echo Please install Python 3.8+ from https://www.python.org/
    pause
    exit /b 1
)

echo [1/3] Checking Python dependencies...
cd /d "%~dp0server"

REM Check if virtual environment exists
if not exist "venv" (
    echo Creating virtual environment...
    python -m venv venv
)

REM Activate virtual environment
call venv\Scripts\activate.bat

REM Install/update dependencies
echo Installing dependencies...
pip install -q -r requirements.txt

echo.
echo [2/3] Starting NexusDeck Companion in desktop mode...
echo A native NexusDeck window will open. The server also listens on
echo http://localhost:8765 for the ESP32 and optional browser access.
echo.

REM Start server + desktop window in its own console (logs stay visible)
start "NexusDeck Companion" cmd /c "python server.py"

echo [3/3] NexusDeck is starting in a desktop window.
echo Controls:
echo   Ctrl+E       - Toggle Studio Mode
echo   Ctrl+S       - Save Current Profile
echo   ESC          - Close Inspector
echo.
echo Closing the window keeps the companion running for your ESP32.
echo Use System (gear) -> Quit in the app, or close the server console, to stop it.
echo.
pause
