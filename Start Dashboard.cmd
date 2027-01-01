@echo off
cd /d "%~dp0"
where python >nul 2>nul
if not errorlevel 1 (
  python floors.py serve --open
  if errorlevel 1 pause
  exit /b
)
where py >nul 2>nul
if not errorlevel 1 (
  py -3 floors.py serve --open
  if errorlevel 1 pause
  exit /b
)
echo Python 3 is required. Install it from python.org, then rerun this launcher.
pause
exit /b 1
