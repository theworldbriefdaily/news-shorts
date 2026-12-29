"""Text-to-speech (free Microsoft Edge neural voices, gTTS fallback) + background music bed."""
import asyncio
import json
import os
import subprocess
import wave

import numpy as np

SR = 48000
GAP = 0.28  # seconds of silence between segments


def _run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "json", path], capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)["format"]["duration"])


async def _edge(text, voice, rate, mp3):
    import edge_tts
    try:
        comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    except TypeError:  # older edge-tts without the boundary option
        comm = edge_tts.Communicate(text, voice, rate=rate)
    words = []
    with open(mp3, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append(chunk["offset"] / 1e7)  # 100ns units -> seconds
    return words


def tts(text, voice, rate, mp3):
    """Returns list of word start times (may be empty)."""
    for attempt in range(3):
        try:
            words = asyncio.run(_edge(text, voice, rate, mp3))
            if duration(mp3) > 0.5:
                return words
        except Exception as e:
            print(f"  edge-tts failed ({e}), retry {attempt + 1}")
    print("  falling back to gTTS")
    from gtts import gTTS
    gTTS(text, lang="hi").save(mp3)
    return []


def to_wav(src, dst):
    _run(["ffmpeg", "-y", "-i", src, "-ac", "1", "-ar", str(SR), "-sample_fmt", "s16", dst])


def read_wav(path):
    with wave.open(path) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768


def write_wav(path, data):
    data = np.clip(data, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((data * 32767).astype(np.int16).tobytes())


def music_bed(seconds, seed=0):
    """Royalty-free soft synth pad + light pulse, generated from scratch."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * SR)) / SR
    progressions = [
        [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)],   # Am F C G
        [(50, 53, 57), (46, 50, 53), (53, 57, 60), (48, 52, 55)],   # Dm Bb F C
        [(52, 55, 59), (48, 52, 55), (55, 59, 62), (50, 54, 57)],   # Em C G D
    ]
    prog = progressions[seed % len(progressions)]
    chord_len = 4.0
    out = np.zeros_like(t)
    for i in range(int(seconds / chord_len) + 1):
        notes = prog[i % len(prog)]
        s, e = int(i * chord_len * SR), int(min(seconds, (i + 1) * chord_len + 0.6) * SR)
        if s >= len(t):
            break
        tt = t[s:e] - i * chord_len
        env = np.minimum(1, tt / 0.8) * np.minimum(1, np.maximum(0, (chord_len + 0.6 - tt) / 0.8))
        seg = np.zeros_like(tt)
        for m in notes:
            f = 440 * 2 ** ((m - 69) / 12)
            seg += np.sin(2 * np.pi * f * tt + rng.random() * 6) * 0.5
            seg += np.sin(2 * np.pi * f * 1.003 * tt) * 0.25
        bass = 440 * 2 ** ((notes[0] - 12 - 69) / 12)
        seg += np.sin(2 * np.pi * bass * tt) * 0.6
        out[s:e] += seg * env
    # soft pulse every beat (100 bpm)
    beat = 60 / 100
    for k in range(int(seconds / beat)):
        s = int(k * beat * SR)
        n = min(int(0.12 * SR), len(t) - s)
        tt = np.arange(n) / SR
        out[s:s + n] += np.sin(2 * np.pi * (90 - 300 * tt) * tt) * np.exp(-tt * 35) * 1.2
    out /= np.max(np.abs(out)) + 1e-9
    fade = np.minimum(1, np.minimum(t / 1.0, (seconds - t) / 1.5))
    return out * fade


def _local(workdir, i, text):
    import hashlib
    p = f"{workdir}/local/{hashlib.md5(text.encode('utf-8')).hexdigest()[:12]}.wav"
    return p if os.path.exists(p) else None


def build_audio(segments, settings, workdir, silent=False, music_seed=0):
    """segments: list of dicts with 'narration'. Adds 'start','dur','words' to each.
    Returns path to the final mixed wav and total duration."""
    parts, cursor = [], 0.35
    for i, seg in enumerate(segments):
        wav = f"{workdir}/seg{i:02d}.wav"
        if silent:  # test mode: estimate ~2.6 words/sec
            d = max(2.0, len(seg["narration"].split()) / 2.6)
            write_wav(wav, np.zeros(int(d * SR)))
            words = []
        elif _local(workdir, i, seg["narration"]):  # voice made on the laptop (VoxCPM2)
            to_wav(_local(workdir, i, seg["narration"]), wav)
            words = []
        else:
            mp3 = f"{workdir}/seg{i:02d}.mp3"
            words = tts(seg["narration"], settings["voice"], settings["voice_rate"], mp3)
            to_wav(mp3, wav)
        audio = read_wav(wav)
        seg["start"], seg["dur"], seg["words"] = cursor, len(audio) / SR, words
        parts.append((cursor, audio))
        cursor += len(audio) / SR + GAP + seg.get("pad", 0.0)
    total = cursor + 0.6
    voice = np.zeros(int(total * SR))
    for start, audio in parts:
        s = int(start * SR)
        voice[s:s + len(audio)] += audio
    peak = np.max(np.abs(voice)) or 1
    voice = voice / peak * 0.92
    mix = voice + music_bed(total, seed=music_seed) * settings["music_volume"]
    out = f"{workdir}/audio.wav"
    write_wav(out, mix * 0.95)
    return out, total
