@echo off
cd /d "%~dp0"
echo === Step 1: voice (your chosen VoxCPM2 voice) ===
if not exist voice mkdir voice
if not exist voice\anchor_ref.wav copy /Y "..\voice_lab\samples\voxcpm2_anchor_seed7.wav" voice\anchor_ref.wav
if not exist voice\anchor_ref.txt python -c "import re;t=open('..\\voice_lab\\audition.py',encoding='utf-8').read();m=re.search(r'TEXT = \((.*?)\)\n',t,re.S);open('voice\\anchor_ref.txt','w',encoding='utf-8').write(''.join(re.findall(r'\"(.*?)\"',m.group(1))))"
set TORCHDYNAMO_DISABLE=1
"C:\Users\GouthamNaik\KinorynModels\voice-env\Scripts\python.exe" local_voice.py
if errorlevel 1 goto fail
echo === Step 2: render video ===
python -m pip install -q numpy Pillow requests edge-tts gTTS
python -m src.main --build-local --no-publish
if errorlevel 1 goto fail
echo.
echo DONE. Check custom\ready\ - play the .mp4 files. If they look good, double-click push_ready.bat
pause
exit /b
:fail
echo SOMETHING FAILED - send me a screenshot of this window.
pause
