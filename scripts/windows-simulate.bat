@echo off
setlocal
set ROOT=%~dp0..
set PY=%ROOT%\host\.venv\Scripts\python.exe
if not exist "%PY%" (
  echo First run scripts\windows-setup.ps1 in PowerShell.
  exit /b 1
)
"%PY%" "%ROOT%\host\viewer.py" --simulate --out "%ROOT%\captures"
exit /b %ERRORLEVEL%
