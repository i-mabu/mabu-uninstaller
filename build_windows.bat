@echo off
rem ------------------------------------------
rem 単体 exe（dist\MabuUninstaller.exe）を作る
rem ------------------------------------------
setlocal
cd /d %~dp0

if not exist .venv\Scripts\python.exe (
    py -3 -m venv .venv || python -m venv .venv
)
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed --name MabuUninstaller --icon assets\mabu-uninstaller.ico --add-data "assets\mabu-uninstaller.ico;assets" --add-data "assets\mabu-uninstaller.png;assets" main.py

echo.
echo できました: dist\MabuUninstaller.exe
pause
endlocal
