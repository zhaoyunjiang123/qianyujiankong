@echo off
chcp 65001 >nul
cd /d "%~dp0..\.."
title 黔舆监控 - Cloudflare 公网隧道
echo ============================================================
echo   黔舆监控 - 启动公网访问
echo ============================================================
echo.

REM ---------- 1. 确保本机后端在运行 ----------
curl -s -m 3 http://127.0.0.1:8000/health >nul 2>&1
if errorlevel 1 (
    echo [1/2] 本机后端未运行，正在启动...
    start "黔舆监控后端" cmd /c ".venv\Scripts\python.exe -m uvicorn trendradar.api.main:app --host 127.0.0.1 --port 8000"
    echo       等待后端就绪...
    timeout /t 8 >nul
) else (
    echo [1/2] 本机后端已在运行 [OK]
)

curl -s -m 3 http://127.0.0.1:8000/health >nul 2>&1
if errorlevel 1 (
    echo [错误] 后端启动失败，请先手动运行 启动项目.bat
    pause
    exit /b 1
)

echo.
echo [2/2] 正在启动 Cloudflare 隧道...
echo       启动成功后访问: https://guizhouqianyujiankong.kdns.fr
echo       请保持此窗口打开，关闭即断开公网访问。
echo.

set "TOKEN_FILE=deploy\cloudflare\.tunnel.token"
if not exist "%TOKEN_FILE%" (
    echo [错误] 找不到 Token 文件: %TOKEN_FILE%
    pause
    exit /b 1
)

set /p TOKEN=<"%TOKEN_FILE%"
if "%TOKEN%"=="" (
    echo [错误] Token 文件为空。
    pause
    exit /b 1
)

tools\cloudflared.exe tunnel run --token %TOKEN%

echo.
echo 隧道已停止。
pause
