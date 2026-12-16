@echo off
REM FactoryMind: starts the backend (port 8000) and the web app (port 5173) in separate windows.
REM First-time setup from the README must be done already (.venv and node_modules).
setlocal
set ROOT=%~dp0

if not exist "%ROOT%.env" (
  echo [!] .env not found. First run: copy .env.example .env  ^(and change JWT_SECRET^)
  pause
  exit /b 1
)
if not exist "%ROOT%backend\.venv\Scripts\python.exe" (
  echo [!] backend\.venv not found. Set up the backend first ^(README, Option B^).
  pause
  exit /b 1
)
if not exist "%ROOT%web\node_modules" (
  echo [i] web\node_modules not found, running npm install...
  pushd "%ROOT%web" && call npm install && popd
)

start "FactoryMind API" cmd /k "cd /d "%ROOT%backend" && .venv\Scripts\python -m uvicorn app.main:app --reload --port 8000"
start "FactoryMind Web" cmd /k "cd /d "%ROOT%web" && npm run dev"

echo.
echo  API  : http://localhost:8000/docs
echo  Web  : http://localhost:5173
echo  To stop, press Ctrl+C in both windows (or close them).
timeout /t 5 >nul
start "" http://localhost:5173
endlocal
