@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" local_gateway.py
if errorlevel 1 pause
