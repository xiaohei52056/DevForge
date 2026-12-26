@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  python -m venv .venv || goto fail
  .venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
)
if not exist dist\index.html (
  call npm ci || goto fail
  call npm run build || goto fail
)
.venv\Scripts\python.exe launch.py
if errorlevel 1 goto fail
exit /b
:fail
pause

