@echo off
setlocal
cd /d "%~dp0"
title Compilar VYBE.exe

if not exist ".venv\Scripts\python.exe" (
  echo Crie o ambiente primeiro rodando iniciar-vybe.bat
  pause
  exit /b 1
)

".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q pyinstaller || goto erro

".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --name VYBE ^
  --add-data "..\app\src\main\assets\bot-musica;assets\bot-musica" ^
  --add-data "..\app\src\main\python;backend" ^
  --collect-all yt_dlp --collect-all uvicorn --collect-all fastapi ^
  vybe_pc.py || goto erro

echo.
echo Pronto: dist\VYBE\VYBE.exe  (a pasta dist\VYBE inteira e portavel)
pause
exit /b 0

:erro
echo.
echo A compilacao falhou. Copie as mensagens acima.
pause
