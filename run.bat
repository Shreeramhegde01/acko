@echo off
REM ClaimDesk — start backend (:8000), customer app (:3000) and ops app (:3001)
REM from the repo root. Everything keeps running until the windows are closed.

set PYTHONUTF8=1

start "ClaimDesk backend :8000" cmd /k python -m uvicorn backend.main:app --port 8000
start "ClaimDesk customer :3000" cmd /k npm run dev -w customer
start "ClaimDesk ops :3001" cmd /k npm run dev -w ops

echo.
echo  Customer app  http://localhost:3000
echo  Ops app        http://localhost:3001
echo  Backend API    http://localhost:8000
echo.
echo Three windows opened. Close them to stop.
