@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=python
where py >nul 2>nul && set PY=py -3
if exist .venv\Scripts\python.exe set PY=.venv\Scripts\python
echo 1. Datos de ejemplo (inventados)
echo 2. Mis datos
set /p OP="Elige 1 o 2: "
if "%OP%"=="2" (%PY% crear_powerbi.py --real) else (%PY% crear_powerbi.py --ejemplo)
pause
