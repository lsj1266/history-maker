@echo off
setlocal enabledelayedexpansion
title HistoryMaker v2.2
cd /d "%~dp0"

echo ============================================================
echo    HistoryMaker v2.2 - AI Documentary Studio
echo ============================================================
echo.

set "PY="
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo [INFO] Python is not installed.
  echo        Please install Python 3.12+ and check "Add python.exe to PATH".
  start "" "https://www.python.org/downloads/"
  pause
  exit /b 1
)

%PY% -c "import sys; sys.exit(0 if sys.version_info>=(3,9) else 1)" >nul 2>nul
if errorlevel 1 (
  echo [INFO] Python 3.9+ is required.
  start "" "https://www.python.org/downloads/"
  pause
  exit /b 1
)

echo [1/3] Checking packages...
%PY% -c "import edge_tts, numpy, PIL" >nul 2>nul
if errorlevel 1 (
  echo       Installing required packages for the first time...
  %PY% -m pip install --upgrade pip --quiet
  %PY% -m pip install edge-tts numpy pillow --quiet
  %PY% -c "import edge_tts, numpy, PIL" >nul 2>nul
  if errorlevel 1 (
    echo [ERROR] Package install failed. Check your internet connection.
    pause
    exit /b 1
  )
)
echo       Ready.

echo [2/3] Checking ffmpeg...
echo [3/3] Starting server at http://127.0.0.1:4320 ...
echo.

:RUN
%PY% -c "import runpy; runpy.run_path('\uc11c\ubc84.py', run_name='__main__')"
set "RC=%errorlevel%"
if "%RC%"=="42" (
  echo.
  echo [UPDATE] Restarting with new version...
  timeout /t 2 >nul
  goto RUN
)
if not "%RC%"=="0" (
  echo.
  echo [ERROR] Server exited with error code %RC%.
  pause
)
endlocal
