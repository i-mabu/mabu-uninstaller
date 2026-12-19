@echo off
rem ------------------------------------------------------------
rem Mabu Uninstaller を起動する（初回は仮想環境を作って依存を入れる）
rem ------------------------------------------------------------
setlocal
cd /d %~dp0

if not exist .venv\Scripts\python.exe (
    echo 初回セットアップ中です。少し時間がかかります...
    py -3 -m venv .venv || python -m venv .venv
    .venv\Scripts\python.exe -m pip install --upgrade pip
    .venv\Scripts\python.exe -m pip install -r requirements.txt
)

.venv\Scripts\python.exe main.py %*
endlocal
