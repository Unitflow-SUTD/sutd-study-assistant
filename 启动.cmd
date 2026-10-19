@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\start-course-sync.ps1" %*
set "UNITFLOW_EXIT=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %UNITFLOW_EXIT%
