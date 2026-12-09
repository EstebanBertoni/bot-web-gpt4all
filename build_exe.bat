@echo off
REM Construye el ejecutable Windows (requiere dependencias instaladas)
python -m pip install -r requirements.txt
python -m playwright install chromium
python -m PyInstaller --noconfirm --onefile --windowed --name BotWebGPT4All main.py
echo.
echo Ejecutable generado en dist\BotWebGPT4All.exe
pause
