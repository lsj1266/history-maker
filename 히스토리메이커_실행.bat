@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
title 히스토리메이커 v2.1 - 역사 다큐 자동 제작 + 유튜브 업로드
cd /d "%~dp0"

echo ============================================================
echo    히스토리메이커 v2.1 - 역사 다큐 자동 제작 + 유튜브 업로드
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
  echo [안내] 파이썬이 설치되어 있지 않습니다.
  echo        열린 페이지에서 Python 3.12 이상을 설치하고
  echo        설치 화면의 "Add python.exe to PATH" 를 꼭 체크하세요.
  start "" "https://www.python.org/downloads/"
  echo.
  pause
  exit /b 1
)

%PY% -c "import sys; sys.exit(0 if sys.version_info>=(3,9) else 1)" >nul 2>nul
if errorlevel 1 (
  echo [안내] 파이썬 3.9 이상이 필요합니다. 새로 설치해 주세요.
  start "" "https://www.python.org/downloads/"
  pause
  exit /b 1
)

echo [1/3] 필요한 부품 확인 중...
%PY% -c "import edge_tts, numpy, PIL" >nul 2>nul
if errorlevel 1 (
  echo       처음 한 번만 자동 설치합니다. 잠시만 기다려 주세요...
  %PY% -m pip install --upgrade pip --quiet
  %PY% -m pip install edge-tts numpy pillow --quiet
  %PY% -c "import edge_tts, numpy, PIL" >nul 2>nul
  if errorlevel 1 (
    echo [오류] 자동 설치에 실패했습니다. 인터넷 연결을 확인한 뒤 다시 실행해 주세요.
    pause
    exit /b 1
  )
)
echo       준비 완료

echo [2/3] ffmpeg 확인 중... (없으면 자동으로 한 번만 받습니다)
echo [3/3] 프로그램을 시작합니다...
echo.
echo   * 이 검은 창을 닫으면 프로그램이 종료됩니다.
echo   * 화면 주소: http://127.0.0.1:4320
echo   * 버튼 하나로 주제 선정부터 유튜브 업로드까지 자동으로 돌아갑니다.
echo   * 새 버전은 작업이 없을 때 자동으로 받아 스스로 다시 시작합니다.
echo.

:RUN
%PY% "서버.py"
set "RC=%errorlevel%"
if "%RC%"=="42" (
  echo.
  echo [업데이트] 새 버전으로 다시 시작합니다...
  timeout /t 2 >nul
  goto RUN
)
if not "%RC%"=="0" (
  echo.
  echo [오류] 프로그램이 비정상 종료되었습니다. 위 내용을 확인해 주세요.
  pause
)
endlocal
