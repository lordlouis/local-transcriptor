@echo off
rem Creates the app's Python environment next to this script: uv downloads a standalone
rem Python 3.12 and the pinned dependencies (requirements.txt). Run by the installer;
rem run it again by hand to repair an installation. "--quiet" skips the final pause.
setlocal
set "APP=%~dp0"
set "APP=%APP:~0,-1%"
set "UV_PYTHON_INSTALL_DIR=%APP%\python"
set "UV_NO_CONFIG=1"
set "UV_NO_CACHE=1"
set "UV_PYTHON_PREFERENCE=only-managed"
set "UV_PYTHON_DOWNLOADS=automatic"
title Local Transcriptor setup

rem A running copy locks files of the environment
powershell -NoProfile -Command "Get-Process | Where-Object { $_.Path -like '%APP%\*' } | Stop-Process -Force" >nul 2>&1

echo Local Transcriptor: downloading Python 3.12 and the dependencies (~450 MB)...
echo.
"%APP%\uv.exe" venv --seed --allow-existing --python 3.12 "%APP%\venv" || goto :fail
set "WHEEL="
for %%w in ("%APP%\wheels\local_transcriptor-*.whl") do set "WHEEL=%%~fw"
if not defined WHEEL goto :fail
"%APP%\uv.exe" pip install --python "%APP%\venv\Scripts\python.exe" -r "%APP%\requirements.txt" ^
    --reinstall-package local-transcriptor "%WHEEL%" || goto :fail
echo.
echo Done.
exit /b 0

:fail
echo.
echo ERROR: the environment could not be created (no internet connection?).
echo Run "%APP%\install-env.cmd" again to retry.
if /i not "%~1"=="--quiet" pause
exit /b 1
