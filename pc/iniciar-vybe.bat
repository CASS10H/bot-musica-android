@echo off
setlocal
cd /d "%~dp0"
title VYBE para PC

set "PYCMD="
where py >nul 2>nul && set "PYCMD=py -3"
if not defined PYCMD where python >nul 2>nul && set "PYCMD=python"
if not defined PYCMD (
  echo Python 3.10 ou superior nao encontrado.
  echo Instale em https://www.python.org/downloads/ e marque "Add python.exe to PATH".
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Preparando o ambiente na primeira execucao...
  %PYCMD% -m venv .venv || goto erro
)

".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q --upgrade pip
set "REQ=requirements-pc.txt"
if not exist "%REQ%" set "REQ=..\app\src\main\python\requirements.txt"
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r "%REQ%" || goto erro

".venv\Scripts\python.exe" vybe_pc.py %*
goto fim

:erro
echo.
echo Falha ao preparar o ambiente. Veja as mensagens acima.
pause

:fim
endlocal
