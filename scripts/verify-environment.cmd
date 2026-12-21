@echo off
setlocal

echo === Python ===
py --version
if errorlevel 1 echo Python launcher was not found.

echo.
echo === Node.js ===
node --version
if errorlevel 1 echo Node.js was not found.

echo.
echo === npm ===
npm --version
if errorlevel 1 echo npm was not found.

echo.
echo === Git ===
git --version
if errorlevel 1 echo Git was not found.

echo.
echo === PostgreSQL client ===
psql --version
if errorlevel 1 echo psql was not found. Install PostgreSQL 16 or newer, or add its bin directory to PATH.

endlocal
