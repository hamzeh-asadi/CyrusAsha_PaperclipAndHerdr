@echo off

REM =============================================================================
REM Unified Dashboard Setup for Paperclip+Herdr
REM File: setup-dashboard.cmd
REM Version: 1.1.0
REM =============================================================================
REM Creator / سازنده:
REM   https://github.com/hamzeh-asadi
REM =============================================================================

setlocal

title Unified Dashboard Setup for Paperclip+Herdr

if "%~1"=="" (
    call "%~dp0manage-services.cmd"
    exit /b
)

cd /d "%~dp0"

if not exist "%~dp0setup-dashboard.ps1" (
    echo [ERROR] setup-dashboard.ps1 was not found next to this file.
    pause
    exit /b 1
)

REM SHIFT leaves %* unchanged for the PowerShell invocation below.
set "DESK_JSON_MODE="
:scan_desk_switches
if "%~1"=="" goto launch_desk
if /I "%~1"=="-ServiceJson" set "DESK_JSON_MODE=1"
shift /1
goto scan_desk_switches

:launch_desk
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup-dashboard.ps1" %*

set EXITCODE=%ERRORLEVEL%
if defined DESK_JSON_MODE exit /b %EXITCODE%

echo.
if %EXITCODE% NEQ 0 (echo [ERROR] Setup finished with exit code %EXITCODE%.) else (echo [DONE] Setup finished.)

pause

exit /b %EXITCODE%
