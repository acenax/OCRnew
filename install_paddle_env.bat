@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo  TMC OCR - ติดตั้ง PaddleOCR Environment
echo ============================================================
echo.

REM ตรวจสอบ Python 3.11
python --version 2>nul | findstr /C:"3.11" >nul
if errorlevel 1 (
    echo [ERROR] ไม่พบ Python 3.11 กรุณาติดตั้ง Python 3.11 ก่อน
    echo         ดาวน์โหลดได้ที่ https://www.python.org/downloads/release/python-3117/
    pause
    exit /b 1
)
echo [OK] Python 3.11 พบแล้ว

REM สร้าง venv
echo.
echo [Step 1] สร้าง Virtual Environment .venv_paddle27 ...
if exist .venv_paddle27 (
    echo        มีอยู่แล้ว ข้าม
) else (
    python -m venv .venv_paddle27
    if errorlevel 1 (
        echo [ERROR] สร้าง venv ไม่สำเร็จ
        pause
        exit /b 1
    )
    echo [OK] สร้าง .venv_paddle27 เสร็จแล้ว
)

REM Activate
call .venv_paddle27\Scripts\activate.bat

REM Upgrade pip
echo.
echo [Step 2] Upgrade pip ...
python -m pip install --upgrade pip --quiet

REM ติดตั้ง constraints ก่อน (pin numpy/opencv)
echo.
echo [Step 3] ติดตั้ง version constraints (numpy, opencv) ...
pip install -c constraints-paddle27.txt numpy==1.26.4 opencv-python==4.6.0.66 opencv-contrib-python==4.6.0.66 --quiet
if errorlevel 1 (
    echo [WARN] ติดตั้ง constraints ไม่สมบูรณ์ ลองต่อไป...
)

REM ติดตั้ง requirements หลัก
echo.
echo [Step 4] ติดตั้ง requirements-paddle27.txt ...
echo          (อาจใช้เวลา 5-15 นาที กรุณารอ...)
pip install -c constraints-paddle27.txt -r requirements-paddle27.txt
if errorlevel 1 (
    echo [ERROR] ติดตั้ง requirements ไม่สำเร็จ
    echo         ลองรัน pip install ทีละตัวเพื่อดูข้อผิดพลาด
    pause
    exit /b 1
)

REM ตรวจสอบ PaddleOCR import
echo.
echo [Step 5] ตรวจสอบ PaddleOCR ...
python -c "from paddleocr import PaddleOCR; print('[OK] PaddleOCR import OK')"
if errorlevel 1 (
    echo [ERROR] PaddleOCR import ไม่สำเร็จ
    pause
    exit /b 1
)

echo.
echo ============================================================
echo  ติดตั้งเสร็จสมบูรณ์!
echo  รันโปรแกรมด้วย: run_paddle_ocr.bat
echo  ตรวจสอบระบบด้วย: python check_paddle_ready.py
echo ============================================================
pause
