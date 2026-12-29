@echo off
setlocal
cd /d "%~dp0"
title Build Fog Roulette

echo ============================================
echo  Fog Roulette - Build the Program Folder
echo ============================================
rem The result is a folder (dist\FogRoulette) with FogRoulette.exe and its support files
rem in _internal. Unlike a single .exe it is never unpacked again at start-up, so the app
rem starts faster. Keep the whole folder together.
rem The zips and WAVs of YOUR data folder (%%APPDATA%%\FogRoulette\resources and ...\sounds,
rem the folders the app uses) are packed into _internal\resources and _internal\sounds. The
rem app reads them from there as built-in zips and default sounds; nothing is copied out.
rem A built-in zip and one of the same name in a user's resources folder are two separate
rem locations (Settings can disable either); a sound in a user's sounds folder wins.
rem At the end, "Fog Roulette <version>.zip" in dist\ holds the whole folder, ready to share.
echo.

rem Find Python the way a double-click on a .py file does: the "py" launcher first, then
rem "python". Each one is really started, so the Microsoft Store placeholder is skipped.
set PY=
for %%P in ("py -3" "python" "python3") do (
    if not defined PY (
        %%~P -c "import sys" >nul 2>nul && set "PY=%%~P"
    )
)
if not defined PY goto nopython

if not exist fog_roulette.py (
    echo fog_roulette.py was not found next to this script.
    goto fail
)
if not exist fogroulette\app.py (
    echo The fogroulette folder was not found next to this script.
    echo Keep fog_roulette.py and the fogroulette folder together.
    goto fail
)

echo [1/3] Installing build tools (Pillow, PyInstaller)...
%PY% -m pip install --upgrade pip pillow pyinstaller
if errorlevel 1 goto fail

rem The icon of the .exe file itself: the one chosen in the app (Settings, App Icon). Your
rem own app_icon.ico next to this script is used instead when there is one.
%PY% fog_roulette.py --export-icon build\exe_icon.ico
if errorlevel 1 goto fail

echo.
rem The bundled Roboto font files always go into the program folder (fogroulette\fonts).
set ADD=--add-data "fogroulette\fonts;fogroulette\fonts"
rem Your zips and sounds go into _internal\resources and _internal\sounds. They are copied
rem into a staging folder first: PyInstaller takes a folder as it is, while a path with *
rem in it would be treated as a pattern (and break on [ ] in a folder name).
set "DATA=%APPDATA%\FogRoulette"
set "STAGE=build\shipped"
if exist "%STAGE%" rmdir /s /q "%STAGE%"
if exist "%DATA%\resources\*.zip" (
    mkdir "%STAGE%\resources"
    copy /y "%DATA%\resources\*.zip" "%STAGE%\resources\" >nul
    set ADD=%ADD% --add-data "%STAGE%\resources;resources"
    echo Shipped zips:
    dir /b "%STAGE%\resources"
) else (
    echo "No zips in %DATA%\resources - the app ships without characters."
)
if exist "%DATA%\sounds\*.wav" (
    mkdir "%STAGE%\sounds"
    copy /y "%DATA%\sounds\*.wav" "%STAGE%\sounds\" >nul
    set ADD=%ADD% --add-data "%STAGE%\sounds;sounds"
    echo Shipped sounds:
    dir /b "%STAGE%\sounds"
)
rem A single FogRoulette.exe from an older build would only cause confusion: remove it.
if exist dist\FogRoulette.exe del /q dist\FogRoulette.exe
echo [2/3] Building the program folder...
%PY% -m PyInstaller --noconfirm --clean --onedir --windowed --icon build\exe_icon.ico %ADD% --name FogRoulette fog_roulette.py
if errorlevel 1 goto fail

rem Windows remembers the icons of files; this makes it show the new one.
ie4uinit.exe -show >nul 2>nul

echo.
echo [3/3] Making the share zip...
set OUT=dist\FogRoulette
rem The version number from fogroulette\version.py names the share zip. It is read from the
rem file's text (no import of the app, which would need tkinter and Pillow).
set VER=
for /f "usebackq delims=" %%V in (`%PY% -c "import re;print(re.findall('^VERSION = .(.+?).$',open('fogroulette/version.py',encoding='utf-8').read(),re.M)[0])"`) do set "VER=%%V"
if not defined VER set "VER=unknown"
set "SHARE=dist\Fog Roulette %VER%.zip"
if exist "%SHARE%" del /q "%SHARE%"
set ZIPOK=1
powershell -NoProfile -Command "Compress-Archive -Path '%OUT%' -DestinationPath '%SHARE%'"
if errorlevel 1 set ZIPOK=
if not defined ZIPOK echo The share zip could not be made; the program folder is fine.

echo.
echo ============================================
echo  Done!  Your app is in this folder:
echo  "%~dp0dist\FogRoulette"
echo  Start it with FogRoulette.exe inside. Keep the folder together.
if defined ZIPOK echo  To share it: "%~dp0%SHARE%"
echo ============================================
explorer "%~dp0dist"
pause
exit /b 0

:nopython
echo Python was not found.
echo Tried: py -3, python, python3
echo Install Python from https://www.python.org/downloads/ (keep "py launcher" ticked),
echo or tell which command starts Python in a command window, then run this again.
pause
exit /b 1

:fail
echo.
echo The build failed. Check the messages above.
pause
exit /b 1
