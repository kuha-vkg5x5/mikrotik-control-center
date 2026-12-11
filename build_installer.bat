@echo off
chcp 65001 >nul
setlocal
if not exist dist\micro\micro.exe (
    echo [ПОМИЛКА] Немає dist\micro\micro.exe. Спочатку запустіть build_exe.bat
    exit /b 1
)
set ISCC=
for %%V in (7 6) do (
    for %%B in ("%ProgramFiles%" "%ProgramFiles(x86)%" "%LOCALAPPDATA%\Programs") do (
        if not defined ISCC if exist "%%~B\Inno Setup %%V\ISCC.exe" set "ISCC=%%~B\Inno Setup %%V\ISCC.exe"
    )
)
if not defined ISCC (
    echo [ПОМИЛКА] Inno Setup не знайдено. Встановіть з https://jrsoftware.org/isdl.php
    exit /b 1
)
"%ISCC%" installer.iss
if errorlevel 1 (
    echo [ПОМИЛКА] Не вдалося створити інсталятор
    exit /b 1
)
echo.
echo Готово: installer_output\MikroTik-Setup.exe
