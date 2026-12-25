@echo off
cd /d "%~dp0"
echo Afterglow Cinema - original silent study demo
echo Open http://127.0.0.1:8766 after server starts. Press Ctrl+C to stop.
where py >nul 2>&1
if %errorlevel% EQU 0 (
  py -3 server.py
) else (
  python server.py
)
pause
