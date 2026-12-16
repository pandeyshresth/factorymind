@echo off
REM FactoryMind: backend (port 8000) aur web (port 5173) dono alag windows me start karta hai.
REM Pehli baar setup README ke hisaab se ho chuka hona chahiye (.venv aur node_modules).
setlocal
set ROOT=%~dp0

if not exist "%ROOT%.env" (
  echo [!] .env nahi mili. Pehle: copy .env.example .env  ^(aur JWT_SECRET badlo^)
  pause
  exit /b 1
)
if not exist "%ROOT%backend\.venv\Scripts\python.exe" (
  echo [!] backend\.venv nahi mila. Pehle backend setup karo ^(README, Option B^).
  pause
  exit /b 1
)
if not exist "%ROOT%web\node_modules" (
  echo [i] web\node_modules nahi mila, npm install chala raha hoon...
  pushd "%ROOT%web" && call npm install && popd
)

start "FactoryMind API" cmd /k "cd /d "%ROOT%backend" && .venv\Scripts\python -m uvicorn app.main:app --reload --port 8000"
start "FactoryMind Web" cmd /k "cd /d "%ROOT%web" && npm run dev"

echo.
echo  API  : http://localhost:8000/docs
echo  Web  : http://localhost:5173
echo  Band karne ke liye dono windows me Ctrl+C dabao (ya window band karo).
timeout /t 5 >nul
start "" http://localhost:5173
endlocal
