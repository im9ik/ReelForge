@echo off
REM ============================================================
REM  Hindi Dub: Studio\2-OUTPUT\parts ke saare video parts ko Hindi mein dub karta hai.
REM  Pehle Split-6-Parts.bat chalayein.
REM  Kisi ek part ko is file par drag-and-drop bhi kar sakte hain.
REM  Dubbed videos: Studio\2-OUTPUT\hindi-dub\  (logo + aakhir mein ending video ke saath)
REM ============================================================
set "TARGET=%~dp0Studio\2-OUTPUT\parts\*\*_part*.mp4"
if not "%~1"=="" set "TARGET=%~f1"
cd /d "%~dp0Studio\system"
set "PY=dub\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo ERROR: Studio\system\dub\.venv nahi mila. Dub setup dobara karna hoga.
  pause
  exit /b 1
)

echo.
echo [1/3] Dialogue alag + English transcript (pehli baar har part ~20 min)...
"%PY%" -W ignore dub\prepare.py "%TARGET%"
if errorlevel 1 goto fail

echo.
echo [2/3] Hindi translation (jahan hindi.json pehle se nahi hai)...
"%PY%" -W ignore dub\auto_translate.py "%TARGET%"
if errorlevel 1 goto fail

echo.
echo [3/3] Hindi awaaz bana kar video mein laga raha hoon (internet chahiye)...
"%PY%" -W ignore dub\render.py "%TARGET%"
if errorlevel 1 goto fail

echo.
echo Ho gaya! Dubbed videos: %~dp0Studio\2-OUTPUT\hindi-dub
pause
exit /b 0

:fail
echo.
echo Kuch gadbad hui - upar ka error dekhein.
pause
exit /b 1
