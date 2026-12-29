@echo off
cd /d "%~dp0"
git add src/main.py src/voice.py src/ready_push.py local_voice_daily.py .gitignore daily_laptop.bat daily_run.bat set_gemini_key.bat setup_daily_task.bat setup_daily_task.ps1 push_daily.bat
git commit -m "Daily videos made on the laptop with the new voice"
git pull --rebase --autostash
git push
pause
