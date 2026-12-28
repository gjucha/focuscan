@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo First run: installing required files...
  py -3 -m venv .venv || goto failed
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto failed
)
start "" ".venv\Scripts\pythonw.exe" -m focuscan
exit /b
:failed
echo Failed. Check that Python 3 is installed and the internet works.
pause
