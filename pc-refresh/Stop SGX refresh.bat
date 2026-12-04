@echo off
rem Stops the hourly SGX refresh on this PC. Run it before you leave the desk.
schtasks /delete /f /tn "SGX refresh" >nul 2>nul
echo The SGX refresh is stopped on this PC.
pause
