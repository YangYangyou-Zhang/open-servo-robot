@echo off
setlocal DisableDelayedExpansion
set "python=python"
if exist "%~dp0.venv\Scripts\python.exe" set "python=%~dp0.venv\Scripts\python.exe"
"%python%" -B "%~dp0desktop.py" --open %*
set "rc=%errorlevel%"
if not "%rc%"=="0" pause
exit /b %rc%
