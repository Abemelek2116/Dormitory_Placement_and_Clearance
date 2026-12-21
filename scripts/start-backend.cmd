@echo off
setlocal
cd /d "%~dp0\.."
if not exist .venv\Scripts\activate.bat (
  echo Virtual environment missing. Run scripts\bootstrap-windows.cmd first.
  exit /b 1
)
call .venv\Scripts\activate.bat
cd backend
python manage.py runserver 127.0.0.1:8000
endlocal
