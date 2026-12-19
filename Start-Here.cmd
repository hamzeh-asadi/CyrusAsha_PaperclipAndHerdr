@echo off
setlocal
call "%~dp0manage-services.cmd" %*
exit /b %ERRORLEVEL%
