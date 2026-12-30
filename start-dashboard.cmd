@echo off
setlocal
cd /d "%~dp0"
set "PY=%~dp0..\MedVision-2D3D\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
set "MEDVISION_DATA_DIR=%USERPROFILE%\.medvision-demo"
echo Demo database: "%MEDVISION_DATA_DIR%\registry.sqlite3"
"%PY%" -c "import streamlit, av, torch, fastapi, httpx, numpy, PIL, multipart" 2>nul
if errorlevel 1 (
  "%PY%" -m pip install -r backend\requirements-api.txt "streamlit>=1.45" av numpy torch
  if errorlevel 1 goto failure
)
"%PY%" -m streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
if not errorlevel 1 exit /b 0
:failure
echo Dashboard startup failed. Review the message above.
pause
exit /b 1
