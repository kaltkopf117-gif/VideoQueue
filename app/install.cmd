@echo off
setlocal DisableDelayedExpansion
set "MODE=install"
if /i "%~1"=="update" set "MODE=update"
title VideoQueue 2.4.6
pushd "%~dp0" || goto fail
if not exist bootstrap.py goto fail
echo VideoQueue 2.4.6 > install.log
echo Checking Python...
call :findpython
if defined PYRUN goto ready
echo Installing Python 3.12 via WinGet...
where winget.exe >nul 2>nul || goto missing
winget install -e --id Python.Python.3.12 --source winget --silent --accept-source-agreements --accept-package-agreements
echo Python WinGet exit code %errorlevel% >> install.log
set "PATH=%LOCALAPPDATA%\Programs\Python\Python312;%ProgramFiles%\Python312;%LOCALAPPDATA%\Programs\Python\Launcher;%PATH%"
call :findpython
if not defined PYRUN goto fail
:ready
%PYRUN% -X utf8 -u bootstrap.py %MODE%
if errorlevel 1 goto fail
echo SUCCESS
pause
exit /b 0
:findpython
set "PYRUN="
py -3 --version >>install.log 2>&1
py -3 -c "import tkinter,sys;sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 set "PYRUN=py -3"
if defined PYRUN exit /b
python -c "import tkinter,sys;sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 set "PYRUN=python"
if defined PYRUN exit /b
py -3.12 -c "import tkinter" >nul 2>&1
if not errorlevel 1 set "PYRUN=py -3.12"
exit /b
:missing
echo Install Microsoft App Installer for WinGet and retry.
:fail
echo FAILED - extract all files and see install.log
pause
exit /b 1
