@echo off
rem Runs the Fog Roulette tests. Double-click this file.
setlocal
cd /d "%~dp0"
title Fog Roulette Tests

rem Find Python the way a double-click on a .py file does: the "py" launcher first, then
rem "python". Each one is really started, so the Microsoft Store placeholder is skipped.
set PY=
for %%P in ("py -3" "python" "python3") do (
    if not defined PY (
        %%~P -c "import sys" >nul 2>nul && set "PY=%%~P"
    )
)
if not defined PY goto nopython

if not exist tests\run_all.py (
    echo The tests folder was not found next to this script.
    goto end
)
%PY% -c "import PIL" >nul 2>nul
if errorlevel 1 (
    echo Pillow is not installed for this Python. Install it with:
    echo     %PY% -m pip install pillow
    goto end
)

for /f "delims=" %%V in ('%PY% --version 2^>^&1') do echo Using %%V  ^(%PY%^)
echo Small windows will open and close by themselves while the tests run.
echo Several run at the same time. Please do not click into them; it takes a few minutes.
echo Your own progress and settings are not touched.
echo.
%PY% tests\run_all.py %*
goto end

:nopython
echo Python was not found.
echo Tried: py -3, python, python3
echo Install Python from https://www.python.org/downloads/ (keep "py launcher" ticked),
echo or tell which command starts Python in a command window, then run this again.

:end
echo.
pause
