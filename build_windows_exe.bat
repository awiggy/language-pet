@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "ORIGINAL_ROOT=%~dp0"
set "ORIGINAL_DIST=%~dp0dist"
set "ZIP_NAME=language-pet-v3.3-windows-x64.zip"
set "LOG_NAME=language-pet-v3.3-build.log"

where py >nul 2>nul
if errorlevel 1 (
  echo Python Launcher was not found. Install 64-bit Python 3.12 first.
  pause
  exit /b 1
)

py -3.12 -c "import struct,sys; sys.exit(0 if struct.calcsize('P') == 8 else 1)" >nul 2>nul
if errorlevel 1 (
  echo 64-bit Python 3.12 was not found.
  pause
  exit /b 1
)

for /f "delims=" %%I in ('py -3.12 -c "import os,secrets,tempfile; print(os.path.join(tempfile.gettempdir(), 'lp-' + secrets.token_hex(4)))"') do set "BUILD_ROOT=%%I"
if not defined BUILD_ROOT (
  echo Could not choose a temporary build directory.
  pause
  exit /b 1
)
if exist "%BUILD_ROOT%" (
  echo Refusing to reuse temporary path: %BUILD_ROOT%
  pause
  exit /b 1
)

set "SOURCE_ROOT=%BUILD_ROOT%\lp-v3.3"
set "BUILD_VENV=%BUILD_ROOT%\venv"
set "BUILD_OUT=%BUILD_ROOT%\out"
set "BUILD_LOG=%BUILD_ROOT%\%LOG_NAME%"
set "LP_PACKAGE_DIR=%BUILD_OUT%\LanguagePet"
set "LP_ZIP_PATH=%BUILD_ROOT%\%ZIP_NAME%"

mkdir "%BUILD_ROOT%" >nul 2>nul
if errorlevel 1 (
  echo Could not create temporary build directory: %BUILD_ROOT%
  pause
  exit /b 1
)
if not exist "%ORIGINAL_DIST%" mkdir "%ORIGINAL_DIST%"

echo Building from a clean short path: %BUILD_ROOT%
echo Full build output will be saved to: %ORIGINAL_DIST%\%LOG_NAME%
call :run_build >"%BUILD_LOG%" 2>&1
set "BUILD_STATUS=%ERRORLEVEL%"
>>"%BUILD_LOG%" echo Build subroutine exit code: %BUILD_STATUS%
type "%BUILD_LOG%"

copy /Y "%BUILD_LOG%" "%ORIGINAL_DIST%\%LOG_NAME%" >nul
if not "%BUILD_STATUS%"=="0" goto :failed
if not exist "%LP_ZIP_PATH%" goto :failed

copy /Y "%LP_ZIP_PATH%" "%ORIGINAL_DIST%\%ZIP_NAME%" >nul
if errorlevel 1 goto :failed

echo.
echo Build complete:
echo   %ORIGINAL_DIST%\%ZIP_NAME%
echo   %ORIGINAL_DIST%\%LOG_NAME%
echo.
echo Do not copy LanguagePet.exe by itself. Send the complete ZIP.

set "LP_CLEANUP_ROOT=%BUILD_ROOT%"
py -3.12 -c "import os,re,shutil,tempfile; from pathlib import Path; p=Path(os.environ['LP_CLEANUP_ROOT']).resolve(); t=Path(tempfile.gettempdir()).resolve(); assert p.parent == t and re.fullmatch(r'lp-[0-9a-f]{8}', p.name); shutil.rmtree(p)" >nul 2>nul
if errorlevel 1 echo Warning: temporary cleanup failed; completed artifacts are safe in the original dist directory.
pause
exit /b 0

:run_build
echo Original source: %ORIGINAL_ROOT%
echo Original output: %ORIGINAL_DIST%
echo Temporary source: %SOURCE_ROOT%
echo.

mkdir "%SOURCE_ROOT%\src"
if errorlevel 1 exit /b 1

rem Explicit source allowlist excludes .env, config.env, .git, MEMORY.md,
rem .venv, .build-venv, build, dist, __pycache__, *.pyc, *.log, and *.pid.
copy /Y "%ORIGINAL_ROOT%.env.example" "%SOURCE_ROOT%\.env.example"
if errorlevel 1 exit /b 1
copy /Y "%ORIGINAL_ROOT%language_pet.spec" "%SOURCE_ROOT%\language_pet.spec"
if errorlevel 1 exit /b 1
copy /Y "%ORIGINAL_ROOT%LICENSE" "%SOURCE_ROOT%\LICENSE"
if errorlevel 1 exit /b 1
copy /Y "%ORIGINAL_ROOT%README-WINDOWS.md" "%SOURCE_ROOT%\README-WINDOWS.md"
if errorlevel 1 exit /b 1
copy /Y "%ORIGINAL_ROOT%TESTING-WINDOWS.md" "%SOURCE_ROOT%\TESTING-WINDOWS.md"
if errorlevel 1 exit /b 1
copy /Y "%ORIGINAL_ROOT%COPY-DIAGNOSTICS.bat" "%SOURCE_ROOT%\COPY-DIAGNOSTICS.bat"
if errorlevel 1 exit /b 1
copy /Y "%ORIGINAL_ROOT%copy-diagnostics.ps1" "%SOURCE_ROOT%\copy-diagnostics.ps1"
if errorlevel 1 exit /b 1
copy /Y "%ORIGINAL_ROOT%requirements.txt" "%SOURCE_ROOT%\requirements.txt"
if errorlevel 1 exit /b 1
copy /Y "%ORIGINAL_ROOT%requirements-build.txt" "%SOURCE_ROOT%\requirements-build.txt"
if errorlevel 1 exit /b 1
copy /Y "%ORIGINAL_ROOT%src\desk_pet_v2.py" "%SOURCE_ROOT%\src\desk_pet_v2.py"
if errorlevel 1 exit /b 1
copy /Y "%ORIGINAL_ROOT%src\qt_desk_pet.py" "%SOURCE_ROOT%\src\qt_desk_pet.py"
if errorlevel 1 exit /b 1
copy /Y "%ORIGINAL_ROOT%src\global_hotkey.py" "%SOURCE_ROOT%\src\global_hotkey.py"
if errorlevel 1 exit /b 1
copy /Y "%ORIGINAL_ROOT%src\clipboard_history.py" "%SOURCE_ROOT%\src\clipboard_history.py"
if errorlevel 1 exit /b 1
copy /Y "%ORIGINAL_ROOT%src\ocr_backend.py" "%SOURCE_ROOT%\src\ocr_backend.py"
if errorlevel 1 exit /b 1

echo Creating fresh build environment...
py -3.12 -m venv "%BUILD_VENV%"
if errorlevel 1 exit /b 1

"%BUILD_VENV%\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 exit /b 1
"%BUILD_VENV%\Scripts\python.exe" -m pip install -r "%SOURCE_ROOT%\requirements-build.txt"
if errorlevel 1 exit /b 1

echo Building complete onedir distribution...
pushd "%SOURCE_ROOT%"
"%BUILD_VENV%\Scripts\python.exe" -m PyInstaller --noconfirm --clean --distpath "%BUILD_OUT%" --workpath "%BUILD_ROOT%\work" language_pet.spec
set "PYINSTALLER_STATUS=%ERRORLEVEL%"
popd
if not "%PYINSTALLER_STATUS%"=="0" exit /b %PYINSTALLER_STATUS%
if not exist "%LP_PACKAGE_DIR%\LanguagePet.exe" exit /b 1
if not exist "%LP_PACKAGE_DIR%\_internal" exit /b 1

copy /Y "%SOURCE_ROOT%\.env.example" "%LP_PACKAGE_DIR%\.env.example"
if errorlevel 1 exit /b 1
copy /Y "%SOURCE_ROOT%\LICENSE" "%LP_PACKAGE_DIR%\LICENSE.txt"
if errorlevel 1 exit /b 1
copy /Y "%SOURCE_ROOT%\README-WINDOWS.md" "%LP_PACKAGE_DIR%\README-WINDOWS.md"
if errorlevel 1 exit /b 1
copy /Y "%SOURCE_ROOT%\TESTING-WINDOWS.md" "%LP_PACKAGE_DIR%\TESTING-WINDOWS.md"
if errorlevel 1 exit /b 1
copy /Y "%SOURCE_ROOT%\COPY-DIAGNOSTICS.bat" "%LP_PACKAGE_DIR%\COPY-DIAGNOSTICS.bat"
if errorlevel 1 exit /b 1
copy /Y "%SOURCE_ROOT%\copy-diagnostics.ps1" "%LP_PACKAGE_DIR%\copy-diagnostics.ps1"
if errorlevel 1 exit /b 1

echo Creating ZIP with Python zipfile...
"%BUILD_VENV%\Scripts\python.exe" -c "import os,zipfile; from pathlib import Path; root=Path(os.environ['LP_PACKAGE_DIR']); target=Path(os.environ['LP_ZIP_PATH']); files=sorted(p for p in root.rglob('*') if p.is_file()); z=zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED); [z.write(p, p.relative_to(root.parent).as_posix()) for p in files]; z.close()"
if errorlevel 1 exit /b 1
exit /b 0

:failed
echo.
echo Windows EXE build failed.
echo Full log: %ORIGINAL_DIST%\%LOG_NAME%
echo Temporary files kept for diagnosis: %BUILD_ROOT%
echo Keep this window open and review the log above.
pause
exit /b 1
