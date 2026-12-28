@echo off
rem Builds Focuscan.exe, a single file that needs no Python on the target computer.
cd /d "%~dp0"
set WORK=%TEMP%\focuscan_build
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check pyinstaller || goto failed
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --onefile --windowed --name Focuscan --distpath . --workpath "%WORK%" --specpath "%WORK%" --paths . "%~dp0focuscan\__main__.py" || goto failed
echo Done: Focuscan.exe
exit /b 0
:failed
echo Build failed.
exit /b 1
