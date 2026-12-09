@echo off
title Reels Studio - Setup
cd /d "%~dp0"
echo === Reels Studio setup ===
where python >nul 2>nul
if errorlevel 1 (
  echo Python nahi mila. python.org se Python 3.11 ya 3.12 install karo aur "Add to PATH" tick karo.
  pause
  exit /b 1
)
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo FFmpeg nahi mila. winget se install kar raha hoon...
  winget install -e --id Gyan.FFmpeg
  echo FFmpeg install ke baad ye window band karo aur setup.bat dobara chalao.
  pause
  exit /b 1
)
if not exist .venv python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
  echo pip install fail hua. Internet check karke dobara chalao.
  pause
  exit /b 1
)
echo Whisper "small" model download ho raha hai (pehli dafa ~480 MB)...
python -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')"
echo.
echo Setup complete. Ab run.bat chalao.
pause
