"""Map-style reel (Remotion, 3D map). Needs Node + the reel/ project. Used on the laptop; raises on any problem so the
caller can fall back to the classic Pillow renderer."""
import json
import os
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REEL = os.path.join(ROOT, "reel")


def available():
    return os.path.isdir(os.path.join(REEL, "node_modules", "remotion")) and bool(shutil.which("npx") or shutil.which("npx.cmd"))


def render_video(script, segs, kinds, total, audio, track, date_label, out, frames=None):
    os.makedirs(os.path.join(REEL, "public"), exist_ok=True)
    aname = "audio_current.wav"
    shutil.copyfile(audio, os.path.join(REEL, "public", aname))
    keep = ("brand", "handle", "intro_l1", "intro_l2", "outro_l1", "outro_l2", "outro_cta", "style")
    props = {"script": script, "segs": [{k: s.get(k) for k in ("start", "dur", "narration", "caption")} for s in segs],
             "kinds": kinds, "total": total, "track": {k: track.get(k, "") for k in keep}, "dateLabel": date_label, "audio": aname}
    pf = os.path.join(REEL, "props_current.json")
    with open(pf, "w", encoding="utf-8") as f:
        json.dump(props, f, ensure_ascii=False)
    npx = shutil.which("npx.cmd") or shutil.which("npx")
    cmd = [npx, "remotion", "render", "src/index.ts", "DailyReel", os.path.abspath(out), f"--props={pf}",
           f"--gl={os.environ.get('REEL_GL', 'swangle')}", "--concurrency=1", "--crf=18", "--log=error"]
    exe = os.environ.get("REEL_CHROME")
    if exe:
        cmd.append(f"--browser-executable={exe}")
    frames = frames or os.environ.get("REEL_FRAMES")
    if frames:
        cmd.append(f"--frames={frames}")
    subprocess.run(cmd, cwd=REEL, check=True)
    if not os.path.exists(out) or os.path.getsize(out) < 50000:
        raise RuntimeError("map render produced no video")
    return out
