@echo off
rem Sets up this PC (first time only) and starts the hourly SGX announcements refresh,
rem 7:38 AM to 5:38 PM on weekdays. Double-click it at each new desk.
setlocal
set "HERE=%~dp0"
set "RT=%LOCALAPPDATA%\SGXRefresh"
title SGX refresh setup
call :runtime || goto :fail
copy /y "%HERE%sgx_refresh.py" "%RT%\" >nul
copy /y "%HERE%config.json" "%RT%\" >nul
echo.
echo Scheduling the hourly refresh on this PC...
schtasks /create /f /tn "SGX refresh" /sc weekly /d MON,TUE,WED,THU,FRI /st 07:38 /ri 60 /du 10:01 /tr "\"%PYW%\" \"%RT%\sgx_refresh.py\"" >nul || goto :fail
echo Done. It runs every hour from 7:38 AM to 5:38 PM on weekdays while you're logged in.
echo.
echo Running one refresh now so you can see it work (takes a few minutes)...
"%PY%" "%RT%\sgx_refresh.py"
echo.
echo All set. Before you leave this desk, double-click "Stop SGX refresh.bat".
pause
exit /b 0

:runtime
rem Python lives in %LOCALAPPDATA%\SGXRefresh on each PC, not in OneDrive.
set "PY=%RT%\python\python.exe"
set "PYW=%RT%\python\pythonw.exe"
if exist "%RT%\python\ok.txt" exit /b 0
echo First time on this PC: setting up (about 1 minute)...
if exist "%RT%\python" rmdir /s /q "%RT%\python"
mkdir "%RT%\python\Lib\site-packages"
if exist "%HERE%runtime\python-3.12.8-embed-amd64.zip" (
  copy /y "%HERE%runtime\python-3.12.8-embed-amd64.zip" "%RT%\py.zip" >nul
) else (
  echo Downloading Python from python.org...
  powershell -NoProfile -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12'; $ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing -UseDefaultCredentials 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-embed-amd64.zip' -OutFile '%RT%\py.zip'"
)
if not exist "%RT%\py.zip" goto :syspy
tar -xf "%RT%\py.zip" -C "%RT%\python" || goto :syspy
(echo python312.zip& echo .& echo Lib\site-packages& echo import site)> "%RT%\python\python312._pth"
for %%W in ("%HERE%wheels\*.whl") do tar -xf "%%W" -C "%RT%\python\Lib\site-packages" || exit /b 1
"%PY%" -c "import playwright" || exit /b 1
echo ok> "%RT%\python\ok.txt"
exit /b 0

:syspy
rem python.org blocked? Fall back to a Python already installed on this PC.
echo Couldn't download Python. Trying a Python installed on this PC...
where py >nul 2>nul || (echo No Python found. Install Python from the Software Center, then run this again.& exit /b 1)
py -3 -m venv "%RT%\venv" || exit /b 1
"%RT%\venv\Scripts\python.exe" -m pip install --no-index --find-links "%HERE%wheels" playwright || exit /b 1
set "PY=%RT%\venv\Scripts\python.exe"
set "PYW=%RT%\venv\Scripts\pythonw.exe"
exit /b 0

:fail
echo.
echo Setup didn't finish. Send a screenshot of this window to Claude.
pause
exit /b 1
