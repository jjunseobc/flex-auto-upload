@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist config.json copy config.example.json config.json >nul
set "API=http://127.0.0.1:8812/"
set "UI=https://jjunseobc.github.io/flex-auto-upload/"
if "%1"=="local" set "UI=http://localhost:8812/"
curl -s -f -o nul "%API%api/state" 2>nul && goto OPEN
pip show playwright >nul 2>&1 || pip install -r requirements.txt
start "flex-auto-upload (close to stop)" /min python flex_server.py
for /l %%i in (1,1,20) do (
  curl -s -f -o nul "%API%api/state" 2>nul && goto OPEN
  timeout /t 1 >nul
)
:OPEN
start "" "%UI%"
