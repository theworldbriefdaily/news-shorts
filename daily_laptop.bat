@echo off
cd /d "%~dp0"
if not exist logs mkdir logs
if /i "%1"=="force" set NS_FORCE=1
call daily_run.bat > logs\last_run.txt 2>&1
exit /b
