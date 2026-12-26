@echo off
title DevForge Bridge
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  python -m venv .venv || goto fail
  .venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
)
.venv\Scripts\python.exe -m backend.bridge
if errorlevel 1 goto fail
exit /b
:fail
pause
