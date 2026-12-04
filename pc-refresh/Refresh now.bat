@echo off
rem Runs one SGX announcements refresh right now, with the browser window visible.
set "RT=%LOCALAPPDATA%\SGXRefresh"
if not exist "%RT%\sgx_refresh.py" (echo Run "Start SGX refresh.bat" first.& pause & exit /b 1)
copy /y "%~dp0sgx_refresh.py" "%RT%\" >nul
copy /y "%~dp0config.json" "%RT%\" >nul
set "PY=%RT%\python\python.exe"
if not exist "%PY%" set "PY=%RT%\venv\Scripts\python.exe"
"%PY%" "%RT%\sgx_refresh.py" --show
pause
