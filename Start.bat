@echo off
cd /d "%~dp0"
set "PY=python"
python --version >nul 2>&1 || set "PY=py"
%PY% -c "import PIL,imageio_ffmpeg,sklearn" 2>nul
if errorlevel 1 %PY% -m pip install -r requirements.txt
echo Keep this window open. Press Ctrl+C to stop.
%PY% dashboard.py
pause
