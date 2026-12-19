@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=python
where py >nul 2>nul && set PY=py -3
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" 2>nul
if errorlevel 1 (
  echo Necesitas Python 3.11 o mas nuevo: https://www.python.org/downloads/
  echo Al instalarlo marca la casilla "Add python.exe to PATH".
  pause
  exit /b 1
)
if not exist .venv\listo (
  echo Primera vez: instalando. Tarda unos minutos...
  %PY% -m venv .venv || goto error
  .venv\Scripts\python -m pip install -r requirements.txt || goto error
  echo ok> .venv\listo
)
.venv\Scripts\python main.py %*
if errorlevel 1 pause
exit /b
:error
echo.
echo Algo fallo al instalar. Mira el mensaje de arriba.
pause
exit /b 1
