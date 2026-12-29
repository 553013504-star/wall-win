@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 安装 WallTV for Windows

set "PY=python"
where py >nul 2>nul && set "PY=py -3"

echo [1/2] 创建虚拟环境...
%PY% -m venv .venv
if errorlevel 1 (
    echo 创建虚拟环境失败，请确认已安装 Python 3.9 及以上版本。
    pause
    exit /b 1
)

echo [2/2] 安装依赖...
".venv\Scripts\python.exe" -m pip install -r requirements.txt --disable-pip-version-check -q
if errorlevel 1 (
    echo 依赖安装失败，请检查网络后重试。
    pause
    exit /b 1
)

echo 安装完成，正在启动 WallTV...
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0main.py"
timeout /t 2 /nobreak >nul
