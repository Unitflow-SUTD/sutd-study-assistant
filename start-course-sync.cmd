@echo off
setlocal
set "UNITFLOW_BACKEND=%~dp0services\backend"
set "UNITFLOW_PYTHON=%UNITFLOW_BACKEND%\.venv\Scripts\python.exe"
if not exist "%UNITFLOW_PYTHON%" (
    echo Run setup-course-sync.cmd first to prepare Python dependencies.
    set "UNITFLOW_EXIT=2"
    goto finish
)
pushd "%UNITFLOW_BACKEND%"
if errorlevel 1 (
    set "UNITFLOW_EXIT=2"
    goto finish
)
set "PYTHONUTF8=1"
"%UNITFLOW_PYTHON%" -m unitflow.adapters.edimension %*
set "UNITFLOW_EXIT=%ERRORLEVEL%"
popd
:finish
if "%~1"=="" pause
exit /b %UNITFLOW_EXIT%
