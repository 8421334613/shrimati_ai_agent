@echo off
echo Stopping KANIX AI Assistant...
powershell -Command "Get-Process -Name python, pythonw -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like '*main.py*' } | Stop-Process -Force"
echo KANIX AI Stopped Successfully.
pause
