@echo off
rem Starts Ultron with the upstream English behaviour (ULTRON_LANG=en).
cd /d "%~dp0"
set ULTRON_LANG=en
start "" ".venv\Scripts\pythonw.exe" -m ultron.ultron_desktop --open
