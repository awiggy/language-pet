@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
  echo Python Launcher was not found. Install 64-bit Python 3.12 first.
  pause
  exit /b 1
)

py -3.12 -c "import sys; print(sys.version)" >nul 2>nul
if errorlevel 1 (
  echo 64-bit Python 3.12 was not found.
  pause
  exit /b 1
)

if not exist ".build-venv\Scripts\python.exe" (
  echo Creating isolated build environment...
  py -3.12 -m venv .build-venv
  if errorlevel 1 goto :failed
)

echo Installing build dependencies...
".build-venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :failed
".build-venv\Scripts\python.exe" -m pip install -r requirements-build.txt
if errorlevel 1 goto :failed

if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

echo Building LanguagePet.exe...
".build-venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean language_pet.spec
if errorlevel 1 goto :failed

if not exist "dist\LanguagePet\LanguagePet.exe" (
  echo Build finished without LanguagePet.exe.
  goto :failed
)

copy /Y ".env.example" "dist\LanguagePet\.env.example" >nul
copy /Y "LICENSE" "dist\LanguagePet\LICENSE.txt" >nul
copy /Y "docs\windows-exe-user-guide.md" "dist\LanguagePet\使用说明.md" >nul

powershell -NoProfile -Command "Compress-Archive -Path 'dist\LanguagePet\*' -DestinationPath 'dist\language-pet-v3.2.2-windows-x64.zip' -Force"
if errorlevel 1 goto :failed

echo.
echo Build complete:
echo   dist\LanguagePet\LanguagePet.exe
echo   dist\language-pet-v3.2.2-windows-x64.zip
echo.
echo Do not copy LanguagePet.exe by itself. Send the complete ZIP.
pause
exit /b 0

:failed
echo.
echo Windows EXE build failed. Keep this window open and review the error above.
pause
exit /b 1
