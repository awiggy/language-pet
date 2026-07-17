@echo off
setlocal
cd /d "%~dp0"

set "PYTHON_CMD="
where py >nul 2>nul
if %errorlevel%==0 set "PYTHON_CMD=py -3"
if not defined PYTHON_CMD (
  where python >nul 2>nul
  if %errorlevel%==0 set "PYTHON_CMD=python"
)
if not defined PYTHON_CMD (
  echo Python 3 was not found. Install Python 3.11 or newer, then run this file again.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating the project environment...
  %PYTHON_CMD% -m venv .venv
  if errorlevel 1 goto :failed
)

echo Checking dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :failed

if not exist ".env" if not defined DEEPSEEK_API_KEY (
  echo No .env file found. Copy .env.example to .env and add DEEPSEEK_API_KEY first.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\pythonw.exe" (
  echo The virtual environment is incomplete: pythonw.exe was not found.
  goto :failed
)

:: Start the GUI independently so the setup console can close.
echo Starting Language Pet...
start "" ".venv\Scripts\pythonw.exe" src\qt_desk_pet.py
if errorlevel 1 goto :failed
exit /b 0

:failed
echo.
echo Language Pet could not start. Read the message above, then check docs\windows-handoff.md.
pause
exit /b 1
