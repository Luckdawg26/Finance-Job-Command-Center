@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0apply-radar-controls-update.ps1"
set "EXITCODE=%ERRORLEVEL%"
echo.
if not "%EXITCODE%"=="0" (
  echo Update stopped with exit code %EXITCODE%. Copy the last screen of output before trying again.
) else (
  echo The updater finished. Open http://localhost:8080 and press Ctrl+F5.
)
pause
exit /b %EXITCODE%
