@echo off
setlocal
cd /d "%~dp0"
if exist "%LOCALAPPDATA%\Aura\venv\Scripts\python.exe" (
  "%LOCALAPPDATA%\Aura\venv\Scripts\python.exe" -I remote.py
  goto finish
)
where py >nul 2>&1
if errorlevel 1 (
  python -I remote.py
) else (
  py -3 -I remote.py
)
:finish
echo.
echo Aura Remote has stopped. If Python is missing, install Python 3.12 from python.org with the launcher.
pause
