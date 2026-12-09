@echo off
rem One double-click start of the live presentation. Close this window to stop it.
rem It prefers the liboqs library inside WSL (the one the study was measured with) and
rem falls back to the Windows virtual environment if WSL is not available.
title PQC IoT live presentation
cd /d "%~dp0"
set URL=http://127.0.0.1:8765

wsl -d Ubuntu -- ~/pqc-venv/bin/python -c "import oqs, pqc_iot" >nul 2>&1
if errorlevel 1 goto windows

rem the server inside WSL cannot open a Windows browser, so wait for it here and open the page
start "" /b powershell -NoProfile -Command "for ($i = 0; $i -lt 90; $i++) { try { Invoke-WebRequest -UseBasicParsing '%URL%/api/results' -TimeoutSec 2 | Out-Null; Start-Process '%URL%'; break } catch { Start-Sleep -Seconds 1 } }"
echo Starting with liboqs inside WSL. The page opens by itself at %URL%
wsl -d Ubuntu --cd "%CD%" -- ~/pqc-venv/bin/python -m pqc_iot live --no-browser
goto done

:windows
if not exist ".venv\Scripts\python.exe" (
  echo Python environment not found. See README.md, "Quick start", then try again.
  goto done
)
echo Starting on Windows. The page opens by itself at %URL%
".venv\Scripts\python.exe" -m pqc_iot live

:done
echo.
echo The presentation server has stopped.
pause
