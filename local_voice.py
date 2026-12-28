"""Runs on the laptop (voice-env python): makes the narration with VoxCPM2, cloned from the approved
'anchor_seed7' reference so every video has the SAME voice. Output: output/<date>/<track>/local/segNN.wav"""
import json, os, re, sys
from datetime import datetime, timedelta, timezone
import numpy as np
import soundfile as sf
import torch

ROOT = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(ROOT, "voice", "anchor_ref.wav")
REF_TEXT = open(os.path.join(ROOT, "voice", "anchor_ref.txt"), encoding="utf-8").read().strip()

pend = json.load(open(os.path.join(ROOT, "custom", "pending.json"), encoding="utf-8"))
script, track = pend["script"], pend["track"]
day = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
out_dir = os.path.join(ROOT, "output", day, track, "local")
os.makedirs(out_dir, exist_ok=True)

# same order as src/main.py build_segments (deep/money style: hook, stories, outro)
texts = [script["hook"]["narration"]] + [s["narration"] for s in script["stories"]] + [script["outro"]["narration"]]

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

for i, text in enumerate(texts):
    parts = [p.strip() for p in re.split(r"(?<=[।?!])\s+", text) if p.strip()]
    wavs = []
    for p in parts:
        wavs.append(speak(p))
        wavs.append(np.zeros(int(sr * 0.12), dtype=np.float32))
    audio = np.concatenate(wavs)
    fn = os.path.join(out_dir, f"seg{i:02d}.wav")
    sf.write(fn, audio, sr)
    print(f"seg{i:02d}: {len(audio)/sr:.1f}s")
print("voice done ->", out_dir)
