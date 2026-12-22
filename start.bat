@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo   KHOI DONG APP CHAM DIEM THUC HANH SAM VAI - BVDK PHU DIEN
echo ============================================================
python -c "import qrcode" 2>nul
if errorlevel 1 (
    echo Dang cai dat thu vien qrcode...
    pip install -r requirements.txt
)
start "" http://localhost:8000/admin
python server.py
pause
