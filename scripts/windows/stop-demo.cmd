@echo off
REM Double-click to stop Pehli Awaaz.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop-demo.ps1" %*
pause
