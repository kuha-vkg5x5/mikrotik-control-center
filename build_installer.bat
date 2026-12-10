@echo off
chcp 65001 >nul
setlocal
if not exist dist\micro.exe (
    echo [ПОМИЛКА] Немає dist\micro.exe. Спочатку запустіть build_exe.bat
    exit /b 1
)
set ISCC=
for %%P in ("%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe" "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe") do (
    if exist %%P set ISCC=%%~P
)
if "%ISCC%"=="" (
    echo [ПОМИЛКА] Inno Setup 6 не знайдено. Встановіть з https://jrsoftware.org/isdl.php
    exit /b 1
)
"%ISCC%" installer.iss
if errorlevel 1 (
    echo [ПОМИЛКА] Не вдалося створити інсталятор
    exit /b 1
)
echo.
echo Готово: installer_output\MikroTik-Setup.exe
