@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Run run_pet_windows.bat once first so the environment is created.
  pause
  exit /b 1
)

if "%~1"=="" (
  echo Usage: run_demo_windows.bat "text to translate"
  pause
  exit /b 1
)

".venv\Scripts\python.exe" src\demo_cli.py --mode quick --text "%~1"
pause
