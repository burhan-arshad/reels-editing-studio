@echo off
title Reels Studio
cd /d "%~dp0"
if not exist .venv (echo Pehle setup.bat chalao & pause & exit /b 1)
call .venv\Scripts\activate.bat
start "" http://127.0.0.1:8765
python -m uvicorn studio.server:app --host 127.0.0.1 --port 8765
pause
