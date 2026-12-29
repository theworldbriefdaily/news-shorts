@echo off
cd /d "%~dp0"
echo Paste your OWN Gemini API key (from aistudio.google.com) and press Enter.
set /p KEY=Key: 
> .env echo GEMINI_API_KEY=%KEY%
echo Saved to .env on this PC only (it is never uploaded).
pause
