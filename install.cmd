@echo off
cd /d "%~dp0"
if not exist config.json copy config.example.json config.json >nul
pip show playwright >nul 2>&1 || pip install -r requirements.txt
python install.py %*
pause
