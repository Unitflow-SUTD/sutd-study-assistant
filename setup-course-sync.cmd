@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\setup-course-sync.ps1" %*
set "UNITFLOW_EXIT=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %UNITFLOW_EXIT%
