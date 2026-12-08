@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
echo Setup complete. Run start.bat.
pause
exit /b 0
:fail
echo Setup failed. Install Python 3.11 or 3.12 from python.org and check your internet connection.
pause
exit /b 1
