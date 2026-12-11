@echo off
cd /d "%~dp0"
echo [1/3] Installing libraries...
py -m pip install -r requirements.txt
if errorlevel 1 goto error
echo.
echo [2/3] Running tests...
py -m pytest -q
if errorlevel 1 goto error
echo.
echo [3/3] Building micro.exe (1-3 minutes)...
py -m PyInstaller --noconfirm micro.spec
if errorlevel 1 goto error
echo.
echo DONE. The program is here: dist\micro\micro.exe  (the whole folder dist\micro is the program)
pause
exit /b 0
:error
echo.
echo BUILD FAILED. Read the messages above and send me the last lines.
pause
exit /b 1
