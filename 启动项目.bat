@echo off
rem TrendRadar one-click launcher
rem Backend: http://localhost:8000  Frontend: http://localhost:3000
cd /d "%~dp0"
start "TrendRadar-Backend" cmd /k ".venv\Scripts\python.exe -m uvicorn trendradar.api.main:app --host 0.0.0.0 --port 8000"
cd trend-fro
start "TrendRadar-Frontend" cmd /k "npm run dev"
echo Backend:  http://localhost:8000/docs
echo Frontend: http://localhost:3000
pause