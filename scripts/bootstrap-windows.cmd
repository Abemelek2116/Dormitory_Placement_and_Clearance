@echo off
setlocal
cd /d "%~dp0\.."

echo [1/4] Checking Python 3.13...
py -3.13 --version
if errorlevel 1 goto :error

echo [2/4] Creating virtual environment...
if not exist .venv py -3.13 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
if errorlevel 1 goto :error
pip install -r backend\requirements.txt
if errorlevel 1 goto :error

echo [3/4] Creating .env if missing...
if not exist .env copy .env.example .env

echo [4/4] Installing frontend dependencies...
cd frontend
npm install
if errorlevel 1 goto :error

echo.
echo Setup packages installed. Configure PostgreSQL and .env, then follow README.md.
endlocal
exit /b 0

:error
echo.
echo Setup stopped because a command failed. Read the error above.
endlocal
exit /b 1
