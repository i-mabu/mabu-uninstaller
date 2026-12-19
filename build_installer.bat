@echo off
rem ------------------------------------------------------------
rem Mabu Uninstaller インストーラーのビルド (Inno Setup 6 が必要)
rem ------------------------------------------------------------
setlocal
cd /d %~dp0

if not exist dist\MabuUninstaller.exe (
  echo 先に build_windows.bat で dist\MabuUninstaller.exe を作ってください。
  exit /b 1
)

set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC (
  echo Inno Setup 6 が見つかりません。https://jrsoftware.org/isinfo.php から入れてください。
  exit /b 1
)

"%ISCC%" installer\MabuUninstaller.iss
if errorlevel 1 exit /b 1
echo 完了: dist\MabuUninstaller-Setup-0.12.0.exe
endlocal
