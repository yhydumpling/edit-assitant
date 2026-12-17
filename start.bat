@echo off
chcp 65001 >nul
set "PATH=%LOCALAPPDATA%\node-lts\node-v22.14.0-win-x64;%PATH%"

echo 启动 Editorial AI 后端 (FastAPI :8000)...
start "Editorial-AI-Backend" cmd /k "cd /d %~dp0backend && .venv\Scripts\uvicorn app.main:app --reload --port 8000"

echo 启动 Editorial AI 前端 (Vite :5173)...
start "Editorial-AI-Frontend" cmd /k "set PATH=%LOCALAPPDATA%\node-lts\node-v22.14.0-win-x64;%PATH% && cd /d %~dp0frontend && npm run dev"

echo 服务已启动，请在浏览器打开 http://localhost:5173
