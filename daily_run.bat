@echo off
cd /d "%~dp0"
echo Started %date% %time%
git pull --rebase --autostash -q
python -m pip install -q -r requirements.txt
echo === 1. news + scripts ===
python -m src.main --daily-prep
python -m src.ready_push
echo === 2. voice (VoxCPM2) ===
set TORCHDYNAMO_DISABLE=1
"C:\Users\GouthamNaik\KinorynModels\voice-env\Scripts\python.exe" local_voice_daily.py
echo === 3. render ===
python -m src.main --daily-build
python -m src.main --daily-done
echo === 4. send to GitHub ===
python -m src.ready_push
echo Finished %date% %time%
