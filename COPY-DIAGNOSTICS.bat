@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul

set "SCRIPT_DIR=%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%copy-diagnostics.ps1"
if errorlevel 1 (
  echo.
  echo 诊断信息复制失败。请按 Win+R，输入以下路径并把日志文件发送给测试负责人：
  echo %%LOCALAPPDATA%%\LanguagePet
  pause
  exit /b 1
)

echo.
echo 诊断信息已经复制到剪贴板。
echo 请直接在聊天窗口中粘贴并发送给测试负责人。
pause
exit /b 0
