@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist config.json copy config.example.json config.json >nul
set "URL=http://localhost:8812/"
curl -s -f -o nul "%URL%api/state" 2>nul && goto OPEN
start "flex-auto-upload" /min python flex_server.py
for /l %%i in (1,1,20) do (
  curl -s -f -o nul "%URL%api/state" 2>nul && goto OPEN
  timeout /t 1 >nul
)
:OPEN
start "" "%URL%"
