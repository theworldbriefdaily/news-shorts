"""Laptop (voice-env python): makes the narration for today's scripts with the approved VoxCPM2 voice.
Reads ready/<day>/<track>/script.json, writes output/<day>/<track>/local/<hash>.wav (the hash names let
src/voice.py find each line). If a video would be too long it drops the last story, like the cloud does."""
import hashlib, json, os, re, sys
from datetime import datetime, timedelta, timezone
import numpy as np
import soundfile as sf
import torch

ROOT = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(ROOT, "voice", "anchor_ref.wav")
REF_TEXT = open(os.path.join(ROOT, "voice", "anchor_ref.txt"), encoding="utf-8").read().strip()
settings = json.load(open(os.path.join(ROOT, "settings.json"), encoding="utf-8"))
day = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
rday = os.path.join(ROOT, "ready", day)
GAP = 0.28


def texts_of(script, style):
    t = [script["hook"]["narration"]] + [s["narration"] for s in script["stories"]]
    if style == "exam" and script.get("quiz"):
        q = script["quiz"]
        L = "ABCD"[q["answer_index"]]
        t += [q["narration"], f"सही जवाब है option {L}: {q['options'][q['answer_index']]}।"]
    return t + [script["outro"]["narration"]]


def key(text):
    return hashlib.md5(text.encode("utf-8")).hexdigest()[:12]


from voxcpm import VoxCPM
m = VoxCPM.from_pretrained("openbmb/VoxCPM2", load_denoiser=False)
sr = m.tts_model.sample_rate


def speak(t):
    torch.manual_seed(7)
    try:
        return np.asarray(m.generate(text=t, prompt_wav_path=REF, prompt_text=REF_TEXT, reference_wav_path=REF,
                                     cfg_value=2.0, inference_timesteps=10))
    except TypeError:
        return np.asarray(m.generate(text=t, reference_wav_path=REF, cfg_value=2.0, inference_timesteps=10))


for track in sorted(os.listdir(rday)) if os.path.isdir(rday) else []:
    sp = os.path.join(rday, track, "script.json")
    if not os.path.exists(sp):
        continue
    try:
        cfg = settings["tracks"][track]
        script = json.load(open(sp, encoding="utf-8"))
        out_dir = os.path.join(ROOT, "output", day, track, "local")
        os.makedirs(out_dir, exist_ok=True)
        while True:
            total = 0.95
            for t in texts_of(script, cfg["style"]):
                fn = os.path.join(out_dir, key(t) + ".wav")
                if not os.path.exists(fn):
                    parts = [p.strip() for p in re.split(r"(?<=[।?!])\s+", t) if p.strip()]
                    w = []
                    for p in parts:
                        w += [speak(p), np.zeros(int(sr * 0.12), dtype=np.float32)]
                    sf.write(fn, np.concatenate(w), sr)
                info = sf.info(fn)
                total += info.frames / info.samplerate + GAP
            print(f"{track}: {total:.1f}s", flush=True)
            if total <= cfg.get("max_duration_sec", 85) or len(script["stories"]) <= 2:
                break
            old_n = len(script["stories"])
            script["stories"].pop()
            for k in ("narration", "caption"):
                if script["hook"].get(k):
                    script["hook"][k] = re.sub(rf"(?<!\d){old_n}(?!\d)", str(old_n - 1), script["hook"][k])
        json.dump(script, open(sp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    except Exception as e:
        import traceback; traceback.print_exc()
        print(f"{track}: voice failed ({e}) - the cloud will make this one")
        try:
            os.remove(sp)  # no script = the cloud falls back for this track
        except OSError:
            pass
print("voice done")
