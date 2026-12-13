@echo off
rem Starts the whole system in Docker on Windows. "docker-start.bat quick" = no AI, no model download. "cpu" = do not look for a graphics card.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0docker\start.ps1" %*
pause
