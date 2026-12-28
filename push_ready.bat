@echo off
cd /d "%~dp0"
git add custom/ready custom/pending.json src/panels.py src/render.py src/main.py src/voice.py src/cover.py src/upload.py src/instagram.py local_voice.py make_hasina_video.bat push_ready.bat
git commit -m "Hasina video made on laptop with new voice"
git pull --rebase --autostash
git push
echo.
echo Pushed. Now on GitHub: Actions - Daily short - Run workflow - tick publish.
pause
