@echo off
cd /d "%~dp0"
git add src/main.py src/render_map.py src/voice.py src/ready_push.py local_voice_daily.py .gitignore daily_laptop.bat daily_run.bat reel/.gitignore reel/package.json reel/tsconfig.json reel/remotion.config.ts reel/src reel/public/map.jpg reel/public/world.json reel/public/Anton.ttf reel/public/Montserrat.ttf reel/public/PermanentMarker.ttf push_daily.bat
git commit -m "Map-style reels (3D map) for the daily videos"
git pull --rebase --autostash
git push
echo.
git status -sb
pause
