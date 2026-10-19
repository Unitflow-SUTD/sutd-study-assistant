@echo off
setlocal
call "%~dp0start-course-sync.cmd" run %*
set "UNITFLOW_EXIT=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %UNITFLOW_EXIT%
