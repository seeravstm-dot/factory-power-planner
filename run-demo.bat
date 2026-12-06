@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo Open http://127.0.0.1:8765 after the server starts
".venv\Scripts\python.exe" -m powerplan.server
exit /b %errorlevel%
:failed
echo Could not set up Python. Check Python 3.11 or 3.12 and internet access for package installation.
pause
exit /b 1

