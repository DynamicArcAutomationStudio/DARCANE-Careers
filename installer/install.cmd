@echo off
REM Double-click this file to install or update DArcane Careers.
REM It runs install.ps1 with PowerShell's script blocking switched off for this one run only.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
pause
