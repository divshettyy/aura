@echo off
setlocal
cd /d "%~dp0"
set "envdir=%LOCALAPPDATA%\Aura\remote-tray-v2"
if not exist "%envdir%\Scripts\pythonw.exe" (
  if exist "%LOCALAPPDATA%\Aura\venv\Scripts\python.exe" (
    "%LOCALAPPDATA%\Aura\venv\Scripts\python.exe" -m venv "%envdir%"
  ) else (
    py -3 -m venv "%envdir%"
  )
  if errorlevel 1 goto failed
)
"%envdir%\Scripts\python.exe" -I -c "import pystray,PIL" 2>nul
if errorlevel 1 (
  "%envdir%\Scripts\python.exe" -I -m pip install pystray==0.19.5 "pillow>=11,<14"
  if errorlevel 1 goto failed
)
start "" "%envdir%\Scripts\pythonw.exe" -I "%~dp0remote.py" --tray
exit /b
:failed
echo Install Python 3.12 with the launcher and check internet access.
pause
