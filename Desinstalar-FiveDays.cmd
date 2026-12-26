@echo off
setlocal
powershell.exe -NoProfile -File "%~dp0Desinstalar-FiveDays.ps1" %*
exit /b %errorlevel%
