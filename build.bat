@echo off
REM Gera dist\MacroRecorderPro.exe (precisa de Python 3.10+ instalado SOMENTE na maquina que compila)
python -m pip install -r requirements.txt || goto :erro
python make_icon.py || goto :erro
python -m PyInstaller --noconfirm --clean --onefile --windowed --name MacroRecorderPro ^
  --icon icon.ico --add-data "icon.ico;." ^
  --hidden-import pynput.keyboard._win32 --hidden-import pynput.mouse._win32 ^
  --exclude-module numpy --exclude-module matplotlib app.py || goto :erro
echo.
echo Pronto: dist\MacroRecorderPro.exe
pause
exit /b 0
:erro
echo Falhou. Veja as mensagens acima.
pause
