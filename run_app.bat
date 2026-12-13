@echo off
chcp 65001 >nul
title EWallet Assistant Control Panel

echo ==========================================
echo       EWALLET ASSISTANT - STARTUP
echo ==========================================

REM Read ports from .env with fallback defaults
set BACKEND_PORT=8000
set FRONTEND_PORT=3000
if exist .env (
    for /f "usebackq tokens=1,* delims==" %%a in (".env") do (
        if /I "%%a"=="BACKEND_PORT" set BACKEND_PORT=%%b
        if /I "%%a"=="FRONTEND_PORT" set FRONTEND_PORT=%%b
    )
)
set BACKEND_PORT=%BACKEND_PORT: =%
set FRONTEND_PORT=%FRONTEND_PORT: =%

echo [INFO] Ports: Backend: %BACKEND_PORT%, User Chatbot: %FRONTEND_PORT%

echo [INFO] Dang kiem tra va don dep cac tien trinh cu tren port %BACKEND_PORT%, %FRONTEND_PORT%...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr "LISTENING" ^| findstr ":%BACKEND_PORT% "') do (
    taskkill /F /PID %%a >nul 2>&1
)
for /f "tokens=5" %%a in ('netstat -ano ^| findstr "LISTENING" ^| findstr ":%FRONTEND_PORT% "') do (
    taskkill /F /PID %%a >nul 2>&1
)
timeout /t 2 >nul

if not exist runtime\pids mkdir runtime\pids

echo [1/2] Dang khoi dong Backend (Uvicorn) chay ngam tren port %BACKEND_PORT%...
powershell -Command "$p = Start-Process cmd -ArgumentList '/c .\.venv\Scripts\uvicorn backend.main:app --host 127.0.0.1 --port %BACKEND_PORT%' -WindowStyle Hidden -PassThru; [IO.File]::WriteAllText('runtime\pids\backend.pid', $p.Id)"

echo [2/2] Dang khoi dong Frontend User (Chatbot) chay ngam tren port %FRONTEND_PORT%...
powershell -Command "$p = Start-Process cmd -ArgumentList '/c cd frontend && npm run dev:user -- --host 127.0.0.1 --port %FRONTEND_PORT%' -WindowStyle Hidden -PassThru; [IO.File]::WriteAllText('runtime\pids\frontend_user.pid', $p.Id)"

echo.
echo ==========================================
echo He thong dang chay ngam!
echo - Backend API:        http://127.0.0.1:%BACKEND_PORT%
echo - User Chatbot UI:    http://127.0.0.1:%FRONTEND_PORT%
echo ==========================================
echo.
echo NHAN PHIM BAT KY TAI DAY DE TAT TOAN BO UNG DUNG...
pause >nul

echo.
echo Dang dong cac dich vu...
if exist runtime\pids\backend.pid (
    set /p BACKEND_PID=<runtime\pids\backend.pid
    taskkill /PID %BACKEND_PID% /T /F >nul 2>&1
)
if exist runtime\pids\frontend_user.pid (
    set /p USER_PID=<runtime\pids\frontend_user.pid
    taskkill /PID %USER_PID% /T /F >nul 2>&1
)
del runtime\pids\backend.pid runtime\pids\frontend_user.pid >nul 2>&1

echo Hoan tat! Tat ca tien trinh da duoc tat.
timeout /t 3 >nul
