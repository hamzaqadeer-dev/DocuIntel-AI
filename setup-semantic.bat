@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements-semantic.txt
if errorlevel 1 echo Semantic installation failed. Offline keyword mode is still available.
pause
