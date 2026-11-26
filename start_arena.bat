@echo off
echo ======================================================================
echo   OOD-VERIFY ARENA v2.0 - ONE-CLICK FULL-STACK LAUNCHER
echo ======================================================================
echo.
echo [1/2] Starting FastAPI Backend Server on http://127.0.0.1:8000 ...
start "OOD-Verify Arena Backend (Port 8000)" cmd /k "cd /d %~dp0backend && python -m uvicorn main:app --host 127.0.0.1 --port 8000"

timeout /t 2 /nobreak >nul

echo [2/2] Clearing stale Next.js .next cache and starting Frontend on http://localhost:3000 ...
if exist "%~dp0frontend\.next" rmdir /s /q "%~dp0frontend\.next"
start "OOD-Verify Arena Frontend (Port 3000)" cmd /k "cd /d %~dp0frontend && set NODE_OPTIONS=--max-old-space-size=4096 && npm run dev"

echo.
echo Both servers are launching in separate terminal windows!
echo Open http://localhost:3000 in your browser once Next.js prints Ready.
