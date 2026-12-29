@echo off
cd /d "%~dp0"
echo Started %date% %time%
git pull --rebase --autostash -q
python -m pip install -q -r requirements.txt
if not exist reel\node_modules\remotion (
  echo === first time: installing the map-video tools ^(a few minutes^) ===
  pushd reel
  call npm install
  popd
)
set REEL_MAP=1
echo === 1. news + scripts ===
python -m src.main --daily-prep
python -m src.ready_push
echo === 2. voice (VoxCPM2) ===
set TORCHDYNAMO_DISABLE=1
"C:\Users\GouthamNaik\KinorynModels\voice-env\Scripts\python.exe" local_voice_daily.py
echo Voice finished %date% %time%
echo === 3. render ===
python -m src.main --daily-build
echo Render finished %date% %time%
python -m src.main --daily-done
echo === 4. send to GitHub ===
python -m src.ready_push
echo Finished %date% %time%
