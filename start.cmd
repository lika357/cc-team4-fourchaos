@echo off
cd /d "%~dp0"
set "PYTHONPATH=%CD%\.deps"
python launch.py
pause
