@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

whoami /groups | findstr "S-1-16-12288" >nul 2>&1
if errorlevel 1 (
  echo 正在请求管理员权限，请在弹出的 UAC 窗口点击“是”...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)

set "PY="
if exist "%~dp0runtime\python\python.exe" set "PY=%~dp0runtime\python\python.exe"
if not defined PY if exist "C:\Users\JiangYe\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe" set "PY=C:\Users\JiangYe\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
if not defined PY (
  for /f "delims=" %%I in ('where python.exe 2^>nul') do if not defined PY set "PY=%%I"
)
if not defined PY (
  for /f "delims=" %%I in ('where py.exe 2^>nul') do if not defined PY set "PY=%%I"
)
if not defined PY (
  echo 没有找到 Python 3.12+。请先安装 Python 并勾选 Add Python to PATH。
  echo 或者在本目录放一个 runtime\python\python.exe。
  pause
  exit /b 1
)

echo 使用 Python: %PY%
"%PY%" "%~dp0run.py"
if errorlevel 1 (
  echo.
  echo 程序异常退出，请查看上方报错或 logs 目录。
  pause
)
