@echo off
cd /d "%~dp0"
echo Afterglow Cinema - local streaming platform
echo Open http://127.0.0.1:8766 when the server starts.
where py >nul 2>&1
if %errorlevel% EQU 0 (
  py -3 master_server.py
) else (
  python master_server.py
)
pause
