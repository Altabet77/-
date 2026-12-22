@echo off
rem يشغّل ألترون بالعربية: يرد بالعربية، يستمع بالعربية، ويتكلم بصوت عربي.
rem Starts Ultron in Arabic (replies, speech-to-text and voice). Right-click the
rem tray icon or the floating orb for options.
cd /d "%~dp0"
set TCL_LIBRARY=
set TK_LIBRARY=
set FOR_DISABLE_CONSOLE_CTRL_HANDLER=1
set ULTRON_LANG=ar
if "%ULTRON_PROVIDER%"=="" set ULTRON_PROVIDER=gemini
if "%ULTRON_BRAIN_MODEL%"=="" set ULTRON_BRAIN_MODEL=gemini-3.5-flash-lite
rem Whisper model for Arabic speech-to-text: small (default, good), medium (better, slower).
if "%ULTRON_ARABIC_STT%"=="" set ULTRON_ARABIC_STT=small
rem Edge neural Arabic voice. Other good ones: ar-SA-HamedNeural, ar-AE-HamdanNeural, ar-EG-SalmaNeural (female).
if "%ULTRON_ARABIC_VOICE%"=="" set ULTRON_ARABIC_VOICE=ar-EG-ShakirNeural
start "" ".venv\Scripts\pythonw.exe" -m ultron.ultron_desktop --open
