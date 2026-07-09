@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist .venv_paddle27\Scripts\activate.bat (
    echo [ERROR] ไม่พบ .venv_paddle27
    echo         กรุณารัน install_paddle_env.bat ก่อน
    pause
    exit /b 1
)

call .venv_paddle27\Scripts\activate.bat
python main.py
pause
