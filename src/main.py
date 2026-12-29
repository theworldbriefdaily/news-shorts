"""Daily pipeline: news -> two different scripts -> voice -> animation -> YouTube + Instagram.

Usage:
  python -m src.main                        # all enabled tracks (needs secrets)
  python -m src.main --track youtube        # only one track
  python -m src.main --no-publish           # make videos, don't post
  python -m src.main --sample               # offline test with sample_*.json (silent audio)
  python -m src.main --sample --preview     # only PNG stills
"""
import argparse
import json
import os
import sys
import traceback
from datetime import datetime, timedelta, timezone

from . import news, render, site, voice

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:  # laptop: keys typed by the user into .env (never committed)
    for _l in open(os.path.join(ROOT, ".env"), encoding="utf-8"):
        if "=" in _l and not _l.lstrip().startswith("#"):
            _k, _v = _l.strip().split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"'))
except FileNotFoundError:
    pass
IST = timezone(timedelta(hours=5, minutes=30))


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_history():
    h = load_json(os.path.join(ROOT, "history.json"), {})
    if "stories" in h:  # old single-track format
        h = {"youtube": h}
    for k in ("youtube", "instagram", "deepdive"):
        h.setdefault(k, {"stories": [], "videos": []})
    return h


# ------------------------------------------------------------------ text for posts
def youtube_description(script, settings, exam=False, deep=False):
    lines = [script["description"].strip(), ""]
    for i, s in enumerate(script["stories"], 1):
        lines.append(f"{i}. {s['headline']} ({s['location']})")
        if s.get("impact"):
            lines.append(f"   Asar: {s['impact']}")
        if deep and s.get("why"):
            lines.append(f"   Kyun zaroori hai: {s['why']}")
        if exam and s.get("exam_fact"):
            lines.append(f"   Exam fact: {s['exam_fact']}")
    q = script.get("quiz")
    if exam and q:
        lines += ["", f"Quiz: {q['question']}", "Jawab comment mein batao!"]
    lines += ["", f"Books, notes & sab sources: {settings['site_url']}",
              "(Link channel page par bhi hai)", "", "Sources:"]
    for s in script["stories"]:
        lines.append(f"- {s['source_name']}: {s['source_link']}")
    if deep:
        lines += ["", "Ye video sirf jaankari ke liye hai, investment advice nahi.",
                  "#Shorts #WorldNews #Explained #CurrentAffairs #HindiNews"]
    elif exam:
        lines += ["", "Ye video sirf jaankari ke liye hai.",
                  "#Shorts #CurrentAffairs #UPSC #SSC #GK #WorldNews"]
    else:
        lines += ["", "Ye video sirf jaankari ke liye hai, investment advice nahi.",
                  "#Shorts #WorldNews #HindiNews #Economy"]
    return "\n".join(lines)


def instagram_caption(script, track):
    lines = [script["title"].replace("#Shorts", "").strip(), ""]
    for i, s in enumerate(script["stories"], 1):
        lines.append(f"{i}. {s['headline']} ({s['location']})")
        if s.get("why"):
            lines.append(f"   Kyun zaroori hai: {s['why']}")
        if s.get("exam_fact"):
            lines.append(f"   Exam fact: {s['exam_fact']}")
    q = script.get("quiz")
    if q:
        lines += ["", f"Quiz: {q['question']}", "Kitne sahi kiye? Comment karo!"]
    lines += ["", "Books & PDF notes: link in bio", "Save karo, revision mein kaam aayega!",
              "Sources: " + ", ".join(sorted({s['source_name'] for s in script['stories']})), ""]
    lines.append(" ".join("#" + h for h in track.get("hashtags", [])))
    return "\n".join(lines)[:2150]


# ------------------------------------------------------------------ one track
def build_segments(script, style):
    segs = [dict(script["hook"])]
    kinds = ["intro"]
    for s in script["stories"]:
        segs.append(dict(narration=s["narration"], caption=s["caption"]))
        kinds.append("story")
    if style == "exam" and script.get("quiz"):
        q = script["quiz"]
        L = "ABCD"[q["answer_index"]]
        segs.append(dict(narration=q["narration"], caption=q["caption"], pad=3.2))
        kinds.append("quiz_q")
        segs.append(dict(narration=f"सही जवाब है option {L}: {q['options'][q['answer_index']]}।",
                         caption=f"Sahi jawab: option {L} - {q['options'][q['answer_index']]}"))
        kinds.append("quiz_a")
    segs.append(dict(script["outro"]))
    kinds.append("outro")
    return segs, kinds


NO_PUBLISH = False


def render_any(script, segs, kinds, total, audio, track, date_label, out, same_as=None):
    """Map-style reel (Remotion) when REEL_MAP=1 and it works here; otherwise the classic Pillow renderer.
    same_as: a video already made in map style - reused as is (its outro text is generic)."""
    if os.environ.get("REEL_MAP") == "1":
        if same_as and os.path.exists(same_as) and getattr(render_any, "last_map", None) == same_as:
            import shutil
            shutil.copyfile(same_as, out)
            return out
        try:
            from . import render_map
            if render_map.available():
                import time as _t
                t0 = _t.time()
                render_map.render_video(script, segs, kinds, total, audio, track, date_label, out)
                print(f"  map-style render took {(_t.time() - t0) / 60:.1f} min")
                render_any.last_map = out
                return out
            print("  map style not installed here - using the classic renderer")
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            print("  map render failed - using the classic renderer")
    render_any.last_map = None
    return render.render_video(script, segs, kinds, total, audio, track, date_label, out)


def post_ready(name, track, settings, history, script, day, ready):
    """Post a video that was made on the laptop (custom/ready/*): Instagram reel + YouTube short."""
    print("  using the video made on the laptop")
    if NO_PUBLISH:
        print("  (no-publish: not posting)")
        return script, None
    post_id, ig_error, yt_ok = None, None, False
    cover = ready["cover"] if os.path.exists(ready["cover"]) else None
    if track.get("publish") and name == "youtube":
        from .upload import upload
        tags = list(dict.fromkeys(script.get("tags", []) + track.get("extra_tags", [])))
        try:
            post_id = upload(ready["ig"], script["title"], youtube_description(script, settings), tags, track, cover)
            yt_ok = True
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            ig_error = e
    elif track.get("publish"):
        from .instagram import publish_reel
        try:
            post_id = publish_reel(ready["ig"], instagram_caption(script, track), track, cover)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            ig_error = e
        if track.get("also_youtube") and os.path.exists(ready["yt"]):
            try:
                from .upload import upload
                yt_track = settings["tracks"]["youtube"]
                tags = list(dict.fromkeys(script.get("tags", []) + yt_track.get("extra_tags", []) + track.get("hashtags", [])))
                yt_id = upload(ready["yt"], script["title"], youtube_description(script, settings, exam=track["style"] == "exam", deep=track["style"] == "deep"), tags, yt_track, cover)
                history["youtube"]["videos"].append({"date": day, "title": script["title"], "id": yt_id, "from": name})
                yt_ok = True
            except Exception:  # noqa: BLE001
                traceback.print_exc()
    if ig_error is None or yt_ok:
        for s_ in script["stories"]:
            history[name]["stories"].append({"key": s_["key"], "title": s_["source_title"], "date": day})
        history[name]["videos"].append({"date": day, "title": script["title"], "id": post_id})
    if ig_error is not None:
        raise ig_error
    return script, post_id


def run_track(name, track, settings, cands, history, now, args):
    day = now.strftime("%Y-%m-%d")
    date_label = now.strftime("%d %b %Y").upper()
    workdir = os.path.join(ROOT, "output", day, name)
    os.makedirs(workdir, exist_ok=True)
    print(f"\n========== {name.upper()} ({track['style']}) ==========")

    if args.sample:
        script = load_json(os.path.join(ROOT, f"sample_{track['style']}.json"), None)
    elif CUSTOM:
        script = CUSTOM["script"]
    elif args.daily_build or os.path.exists(os.path.join(ROOT, "ready", day, name, "video.mp4")):
        script = load_json(os.path.join(ROOT, "ready", day, name, "script.json"), None)
    else:
        seen = {h["key"] for h in history[name]["stories"]}
        if name == "deepdive":  # keep it distinct from today's other videos
            seen |= {h["key"] for k in ("youtube", "instagram") for h in history[k]["stories"]
                     if h.get("date") == day}
        fresh = [c for c in cands if c["key"] not in seen]
        print(f"  {len(fresh)} fresh candidates")
        if len(fresh) < (1 if track["stories"] == 1 else 3):
            raise RuntimeError("Not enough fresh news")
        from .script_writer import write_script
        script = write_script(fresh, settings, track, now.strftime("%A, %d %B %Y"))
    save_json(os.path.join(workdir, "script.json"), script)

    ready = None
    if CUSTOM and not args.build_local:
        k0 = script["stories"][0]["key"]
        rd = os.path.join(ROOT, "custom", "ready")
        if os.path.exists(os.path.join(rd, k0 + ".mp4")):
            ready = {"ig": os.path.join(rd, k0 + ".mp4"), "yt": os.path.join(rd, k0 + "_yt.mp4"),
                     "cover": os.path.join(rd, k0 + "_cover.jpg")}
    rdir = os.path.join(ROOT, "ready", day, name)
    if not CUSTOM and not args.daily_build and os.path.exists(os.path.join(rdir, "video.mp4")):
        ready = {"ig": os.path.join(rdir, "video.mp4"), "yt": os.path.join(rdir, "video_yt.mp4"),
                 "cover": os.path.join(rdir, "cover.jpg")}
    if ready:
        return post_ready(name, track, settings, history, script, day, ready)

    print("  voiceover")
    while True:
        segs, kinds = build_segments(script, track["style"])
        audio, total = voice.build_audio(segs, settings, workdir, silent=args.sample or bool(os.environ.get("NS_SILENT")),
                                         music_seed=now.toordinal() + len(name))
        if total <= track.get("max_duration_sec", 85) or len(script["stories"]) <= 2:
            break
        print(f"  {total:.1f}s too long, dropping last story")
        old_n = len(script["stories"])
        script["stories"].pop()
        # keep the spoken/written intro in sync with the new story count
        import re
        for k in ("narration", "caption"):
            if isinstance(script.get("hook"), dict) and script["hook"].get(k):
                script["hook"][k] = re.sub(rf"(?<!\d){old_n}(?!\d)", str(old_n - 1), script["hook"][k])
    print(f"  duration {total:.1f}s")
    save_json(os.path.join(workdir, "script.json"), script)  # final version (after any dropped story)

    out = os.path.join(workdir, f"{name}_{day}.mp4")
    if args.preview:
        b = [s["start"] for s in segs]
        times = [b[0] + 1.5] + [x + 3.0 for x in b[1:-1]] + [b[-1] + 1.4]
        if "quiz_q" in kinds:
            times.append(b[kinds.index("quiz_a")] - 1.5)
        print(render.render_video(script, segs, kinds, total, audio, track, date_label, out, times))
        return script, None
    render_any(script, segs, kinds, total, audio, track, date_label, out)
    main_out = out
    print(f"  saved {out}")
    if args.build_local or args.daily_build:
        import shutil
        from .cover import make_cover
        if args.daily_build:
            rd = os.path.join(ROOT, "ready", day, name)
            names = ("video.mp4", "video_yt.mp4", "cover.jpg")
        else:
            rd = os.path.join(ROOT, "custom", "ready")
            k0 = script["stories"][0]["key"]
            names = (k0 + ".mp4", k0 + "_yt.mp4", k0 + "_cover.jpg")
        os.makedirs(rd, exist_ok=True)
        shutil.copyfile(out, os.path.join(rd, names[0]))
        if args.build_local or track.get("also_youtube"):
            variant = {**track, **track.get("youtube_variant", {})}
            render_any(script, segs, kinds, total, audio, variant, date_label, os.path.join(rd, names[1]), same_as=main_out)
        make_cover(script, track, date_label, os.path.join(rd, names[2]))
        if args.daily_build:
            save_json(os.path.join(rd, "script.json"), script)
        print(f"  READY files written to {rd}")
        return script, None

    post_id = None
    ig_error = None
    if track.get("publish") and not args.no_publish and not args.sample:
        if name == "youtube":
            from .upload import upload
            tags = list(dict.fromkeys(script.get("tags", []) + track.get("extra_tags", [])))
            post_id = upload(out, script["title"], youtube_description(script, settings), tags, track)
        else:
            from .instagram import publish_reel
            try:
                post_id = publish_reel(out, instagram_caption(script, track), track)
            except Exception as e:  # don't let an Instagram problem stop the YouTube copy below
                traceback.print_exc()
                ig_error = e
                print("  Instagram post failed; still doing the YouTube upload for this video")
    else:
        print("  publishing skipped")
        with open(os.path.join(workdir, "post_text.txt"), "w", encoding="utf-8") as f:
            f.write(script["title"] + "\n\n" + (youtube_description(script, settings) if name == "youtube"
                                                 else instagram_caption(script, track)))

    # optional: also post this track's video to the YouTube channel (own outro text: no "link in bio")
    yt_ok = False
    if (track.get("also_youtube") and track.get("publish") and not args.no_publish
            and not args.sample and "youtube" in settings["tracks"]):
        try:
            from .upload import upload
            yt_track = settings["tracks"]["youtube"]
            variant = {**track, **track.get("youtube_variant", {})}
            out_yt = os.path.join(workdir, f"{name}_for_youtube_{day}.mp4")
            render_any(script, segs, kinds, total, audio, variant, date_label, out_yt, same_as=main_out)
            tags = list(dict.fromkeys(script.get("tags", []) + yt_track.get("extra_tags", []) + track.get("hashtags", [])))
            yt_id = upload(out_yt, script["title"], youtube_description(script, settings, exam=track["style"] == "exam", deep=track["style"] == "deep"), tags, yt_track)
            history["youtube"]["videos"].append({"date": day, "title": script["title"], "id": yt_id, "from": name})
            yt_ok = True
        except Exception:  # never let this undo a successful Instagram post
            traceback.print_exc()
            print("  extra YouTube upload failed (Instagram post is unaffected)")

    # remember today's stories if the video went out anywhere (so tomorrow does not repeat them)
    if not args.sample and (ig_error is None or yt_ok):
        for s in script["stories"]:
            history[name]["stories"].append({"key": s["key"], "title": s["source_title"], "date": day})
        history[name]["videos"].append({"date": day, "title": script["title"], "id": post_id})
        history[name]["stories"] = history[name]["stories"][-400:]
        history[name]["videos"] = history[name]["videos"][-400:]
    if ig_error is not None:
        raise ig_error  # keep the run marked as failed so the problem stays visible
    return script, post_id


CUSTOM = None


def load_custom(history, day):
    """One-off hand-written video: custom/pending.json is used only on its own date, only once."""
    c = load_json(os.path.join(ROOT, "custom", "pending.json"), None)
    if not c or day not in (c.get("dates") or [c.get("date")]):
        return None
    keys = {h["key"] for t in history.values() for h in t.get("stories", [])}
    if any(s["key"] in keys for s in c["script"]["stories"]):
        return None
    return c


def daily_prep(names, settings, history, now, rday):
    """Laptop, 10:00: news + Gemini scripts for every track; the voice/render steps come after."""
    if now.hour * 60 + now.minute > 10 * 60 + 25 and not os.environ.get("NS_FORCE"):
        print("Too late today (the cloud job posts at 10:30) - skipping the laptop run")
        return
    if os.path.exists(os.path.join(rday, "DONE")) and not os.environ.get("NS_FORCE"):
        print("Already done today")
        return
    os.makedirs(rday, exist_ok=True)
    sf = os.path.join(rday, "STARTED")
    if os.path.exists(sf) and not os.environ.get("NS_FORCE"):
        import time
        if time.time() - os.path.getmtime(sf) < 90 * 60:
            print("Another laptop run is already working on today's videos - skipping this one")
            return
    open(sf, "w").write(now.isoformat())
    day = now.strftime("%Y-%m-%d")
    print("Fetching news")
    cands = news.get_candidates(settings["feeds"], [], limit=60)
    from .script_writer import write_script
    todays = set()
    for name in names:
        track = settings["tracks"][name]
        try:
            seen = {h["key"] for h in history[name]["stories"]}
            if name == "deepdive":
                seen |= todays
            fresh = [c for c in cands if c["key"] not in seen]
            if len(fresh) < (1 if track["stories"] == 1 else 3):
                raise RuntimeError("Not enough fresh news")
            script = write_script(fresh, settings, track, now.strftime("%A, %d %B %Y"))
            d = os.path.join(rday, name)
            os.makedirs(d, exist_ok=True)
            save_json(os.path.join(d, "script.json"), script)
            todays |= {s["key"] for s in script["stories"]}
            print(f"  {name}: script ready")
        except Exception:
            traceback.print_exc()
            print(f"  {name}: script failed - the cloud will make this one")


def wait_for_laptop(rday):
    """Cloud: wait up to 12 min for the laptop to start today's videos, then up to 28 min for it to finish."""
    import subprocess
    import time

    def pull():  # the laptop keeps today's files on the throw-away branch "ready" (no repo growth)
        r = subprocess.run("git fetch -q origin ready && git archive FETCH_HEAD | tar -x -C .", shell=True,
                           cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            print("  (no ready branch yet)", r.stderr.strip()[:120])
    started, done = os.path.join(rday, "STARTED"), os.path.join(rday, "DONE")
    pull()
    end = time.time() + 12 * 60
    while not os.path.exists(started) and time.time() < end:
        print("  waiting for the laptop to start...")
        time.sleep(60)
        pull()
    if not os.path.exists(started):
        print("No laptop run today - the cloud makes the videos itself")
        return
    end = time.time() + 28 * 60
    while not os.path.exists(done) and time.time() < end:
        print("  waiting for the laptop videos...")
        time.sleep(60)
        pull()
    print("Laptop videos ready" if os.path.exists(done) else "Laptop timed out - fallback")


def main():
    global CUSTOM
    ap = argparse.ArgumentParser()
    ap.add_argument("--track", default="all")
    ap.add_argument("--no-publish", action="store_true")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--build-local", action="store_true", help="laptop: render the custom video + save to custom/ready, post nothing")
    ap.add_argument("--daily-prep", action="store_true", help="laptop: write today's scripts into ready/<day>/")
    ap.add_argument("--daily-build", action="store_true", help="laptop: render today's videos from ready/<day>/*/script.json")
    ap.add_argument("--daily-done", action="store_true", help="laptop: mark ready/<day> finished")
    args = ap.parse_args()
    global NO_PUBLISH
    NO_PUBLISH = args.no_publish

    settings = load_json(os.path.join(ROOT, "settings.json"), {})
    history = load_history()
    now = datetime.now(IST)

    names = [n for n, t in settings["tracks"].items()
             if t.get("enabled", True) and args.track in ("all", n)]
    day = now.strftime("%Y-%m-%d")
    rday = os.path.join(ROOT, "ready", day)
    if args.daily_done:
        os.makedirs(rday, exist_ok=True)
        open(os.path.join(rday, "DONE"), "w").write(now.isoformat())
        return
    if args.daily_prep:
        return daily_prep(names, settings, history, now, rday)
    if args.daily_build:
        names = [n for n in names if os.path.exists(os.path.join(rday, n, "script.json"))]
    elif not args.sample and not args.preview and not args.no_publish and not os.environ.get("NS_NO_WAIT"):
        wait_for_laptop(rday)
    if not args.sample:
        CUSTOM = load_custom(history, now.strftime("%Y-%m-%d"))
    if CUSTOM:
        print("Custom one-off video found: only the", CUSTOM["track"], "track will run")
        names = [CUSTOM["track"]]
    cands = []
    need_news = [n for n in names if not os.path.exists(os.path.join(rday, n, "video.mp4"))]
    if not args.sample and not CUSTOM and not args.daily_build and need_news:
        print("Fetching news")
        cands = news.get_candidates(settings["feeds"], [], limit=60)
        print(f"  {len(cands)} candidates")

    results, failed = {}, []
    for name in names:
        try:
            results[name] = run_track(name, settings["tracks"][name], settings, cands, history, now, args)
        except Exception:
            traceback.print_exc()
            failed.append(name)

    if not args.sample:
        save_json(os.path.join(ROOT, "history.json"), history)
    if not args.preview and not args.daily_build:
        site.build(ROOT, settings, {k: v[0] for k, v in results.items()}, now)
    if failed:
        sys.exit(f"Failed tracks: {failed}")


if __name__ == "__main__":
    main()
