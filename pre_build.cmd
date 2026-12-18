@echo off
setlocal
if not "%~2"=="" goto usage
if not "%~1"=="" if /i not "%~1"=="--run" goto usage

python "%~dp0generate_icon.py"
if errorlevel 1 exit /b 1
if /i "%~1"=="--run" (
    python "%~dp0repobender.py"
    exit /b
)
exit /b 0

:usage
echo Usage: pre_build.cmd [--run] 1>&2
exit /b 2
