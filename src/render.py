"""Motion-graphics renderer: draws every frame with Pillow and pipes it to ffmpeg.

Layout is 1080x1920 (9:16). Important content stays inside the Shorts safe area
(away from the right-hand button column and the bottom title overlay).
"""
import json
import math
import os
import subprocess
from collections import OrderedDict
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = os.path.join(ROOT, "fonts")
LAND_PATH = os.path.join(ROOT, "assets", "land.geojson")

GOLD = (255, 197, 61)
ACCENTS = {
    "WORLD": (59, 167, 255), "POLITICS": (255, 90, 95), "ECONOMY": (47, 209, 139),
    "SCIENCE": (167, 139, 250), "TECH": (34, 211, 238), "CLIMATE": (245, 158, 11),
    "HEALTH": (52, 211, 153), "SPORTS": (251, 146, 60), "SPACE": (129, 140, 248),
    "CULTURE": (244, 114, 182), "DIPLOMACY": (96, 165, 250), "DISASTER": (239, 68, 68),
}
WHITE = (255, 255, 255)
MUTED = (170, 180, 205)

GLOBE_C = (540, 610)
GLOBE_R = 290
TR = 0.55  # transition seconds


# ---------------------------------------------------------------- helpers
@lru_cache(maxsize=64)
def font(name, size, weight=None):
    f = ImageFont.truetype(os.path.join(FONT_DIR, name), size)
    if weight:
        f.set_variation_by_name(weight)
    return f


def F(size, weight="Bold"):
    return font("Montserrat.ttf", size, weight)


def ANTON(size):
    return font("Anton.ttf", size)


def ease_out(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def ease_io(x):
    x = min(1.0, max(0.0, x))
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def back_out(x):
    x = min(1.0, max(0.0, x))
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def fade(img, a):
    if a >= 0.999:
        return img
    a = max(0.0, a)
    img = img.copy()
    img.putalpha(img.getchannel("A").point([int(v * a) for v in range(256)]))
    return img


def paste(frame, img, x, y, a=1.0):
    if a <= 0.01:
        return
    img = fade(img, a)
    frame.paste(img, (int(x), int(y)), img)


def text_img(text, fnt, fill=WHITE, stroke=0, stroke_fill=(0, 0, 0)):
    l, t, r, b = fnt.getbbox(text, stroke_width=stroke)
    img = Image.new("RGBA", (r - l + 4, b - t + 4), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((2 - l, 2 - t), text, font=fnt, fill=fill,
                             stroke_width=stroke, stroke_fill=stroke_fill)
    return img


def pill(text, fnt, bg, fg=WHITE, padx=26, pady=14, radius=None, outline=None):
    ti = text_img(text, fnt, fg)
    w, h = ti.width + padx * 2, ti.height + pady * 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius or h // 2, fill=bg,
                        outline=outline, width=3 if outline else 0)
    img.paste(ti, (padx, pady), ti)
    return img


def wrap(words, fnt, max_w):
    lines, cur = [], []
    for w in words:
        trial = " ".join(cur + [w])
        if cur and fnt.getlength(trial) > max_w:
            lines.append(cur)
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------- background
def make_background(accent, base=(8, 12, 28)):
    y = np.linspace(0, 1, H)[:, None]
    top = np.array(base, dtype=np.float32)
    bot = np.array(mix(base, accent, 0.22), dtype=np.float32)
    grad = top + (bot - top) * (y ** 1.4)[..., None]
    grad = np.repeat(grad, W, axis=1)
    # radial glow behind globe
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt((xx - GLOBE_C[0]) ** 2 + (yy - GLOBE_C[1]) ** 2) / (GLOBE_R * 1.9)
    glow = np.clip(1 - d, 0, 1) ** 2 * 0.45
    grad += glow[..., None] * np.array(accent, dtype=np.float32) * 0.55
    # faint diagonal grid lines
    grid = ((xx + yy) % 90 < 2) * 6.0
    grad += grid[..., None]
    return Image.fromarray(np.clip(grad, 0, 255).astype(np.uint8), "RGB")


class Particles:
    def __init__(self, n=55, seed=7):
        rng = np.random.default_rng(seed)
        self.x = rng.uniform(0, W, n)
        self.y = rng.uniform(0, H, n)
        self.v = rng.uniform(15, 60, n)
        self.r = rng.uniform(1.5, 4.0, n)
        self.b = rng.uniform(0.15, 0.5, n)

    def draw(self, d, t, accent):
        ys = (self.y - self.v * t) % H
        xs = self.x + np.sin(t * 0.6 + self.y) * 12
        for x, y, r, b in zip(xs, ys, self.r, self.b):
            c = mix((20, 26, 48), accent, b)
            d.ellipse((x - r, y - r, x + r, y + r), fill=c)


# ---------------------------------------------------------------- globe
def _load_land_points(step=2.0):
    """Dot-matrix land from Natural Earth (optional; downloaded by the workflow)."""
    cache = LAND_PATH + f".dots{step}.npy"
    if os.path.exists(cache):
        return np.load(cache)
    if not os.path.exists(LAND_PATH):
        return None
    gj = None
    for attempt in range(2):  # a bad/partial download must never stop the videos
        try:
            with open(LAND_PATH, encoding="utf-8") as f:
                gj = json.load(f)
            break
        except (ValueError, OSError):
            if attempt == 0:
                try:
                    import requests
                    r = requests.get("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_land.geojson", timeout=60)
                    r.raise_for_status()
                    json.loads(r.text)
                    with open(LAND_PATH, "w", encoding="utf-8") as f:
                        f.write(r.text)
                    continue
                except Exception:  # noqa: BLE001
                    pass
            print("  land map unusable; drawing the globe without land dots")
            return None
    lons = np.arange(-180 + step / 2, 180, step)
    lats = np.arange(-60 + step / 2, 84, step)
    LO, LA = np.meshgrid(lons, lats)
    px, py = LO.ravel(), LA.ravel()
    inside = np.zeros(px.shape, bool)
    for feat in gj["features"]:
        g = feat["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            ring = np.array(poly[0])
            x0, y0 = ring[:, 0], ring[:, 1]
            x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
            bb = (px >= x0.min()) & (px <= x0.max()) & (py >= y0.min()) & (py <= y0.max())
            idx = np.nonzero(bb)[0]
            if not len(idx):
                continue
            X, Y = px[idx][:, None], py[idx][:, None]
            cond = (y0 > Y) != (y1 > Y)
            xint = (x1 - x0) * (Y - y0) / np.where(y1 - y0 == 0, 1e-9, y1 - y0) + x0
            hit = np.sum(cond & (X < xint), axis=1) % 2 == 1
            inside[idx[hit]] = ~inside[idx[hit]]
    pts = np.stack([py[inside], px[inside]], 1)
    np.save(cache, pts)
    return pts


def project(lat, lon, lat0, lon0, R):
    la, lo = np.radians(lat), np.radians(lon)
    la0, lo0 = math.radians(lat0), math.radians(lon0)
    cosc = math.sin(la0) * np.sin(la) + math.cos(la0) * np.cos(la) * np.cos(lo - lo0)
    x = R * np.cos(la) * np.sin(lo - lo0)
    y = R * (math.cos(la0) * np.sin(la) - math.sin(la0) * np.cos(la) * np.cos(lo - lo0))
    return x, -y, cosc


class Globe:
    SIZE = GLOBE_R * 2 + 80

    def __init__(self):
        self.land = _load_land_points()
        self.cache = OrderedDict()
        grat = []
        for lon in range(-180, 180, 20):
            lat = np.linspace(-90, 90, 61)
            grat.append((lat, np.full_like(lat, lon)))
        for lat in range(-60, 90, 20):
            lon = np.linspace(-180, 180, 121)
            grat.append((np.full_like(lon, lat), lon))
        self.grat = grat

    def render(self, lat0, lon0, accent):
        key = (round(lat0 * 2) / 2, round(lon0 * 2) / 2, accent)
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        lat0, lon0 = key[0], key[1]
        S, R, c = self.SIZE, GLOBE_R, self.SIZE / 2
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        # atmosphere glow
        glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse((c - R - 18, c - R - 18, c + R + 18, c + R + 18),
                                     fill=accent + (90,))
        img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(18)))
        d = ImageDraw.Draw(img)
        d.ellipse((c - R, c - R, c + R, c + R), fill=mix((6, 10, 24), accent, 0.12) + (255,))
        for lat, lon in self.grat:
            x, y, v = project(lat, lon, lat0, lon0, R)
            seg = []
            for xi, yi, vi in zip(x, y, v):
                if vi > 0:
                    seg.append((c + xi, c + yi))
                elif len(seg) > 1:
                    d.line(seg, fill=accent + (55,), width=2)
                    seg = []
                else:
                    seg = []
            if len(seg) > 1:
                d.line(seg, fill=accent + (55,), width=2)
        if self.land is not None:
            x, y, v = project(self.land[:, 0], self.land[:, 1], lat0, lon0, R)
            m = v > 0.02
            for xi, yi, vi in zip(x[m], y[m], v[m]):
                r = 2.2 + 1.6 * vi
                col = mix((40, 50, 80), accent, 0.35 + 0.65 * vi)
                d.ellipse((c + xi - r, c + yi - r, c + xi + r, c + yi + r), fill=col + (255,))
        # rim + shading
        d.ellipse((c - R, c - R, c + R, c + R), outline=accent + (200,), width=4)
        self.cache[key] = img
        if len(self.cache) > 80:
            self.cache.popitem(last=False)
        return img


def draw_pin(frame, d, x, y, t_local, accent):
    drop = back_out((t_local - 0.35) / 0.45)
    if drop <= 0:
        return
    yy = y - (1 - drop) * 120
    # pulse rings
    for k in range(2):
        p = ((t_local * 0.8 + k * 0.5) % 1.0)
        r = 10 + p * 60
        a = int(200 * (1 - p))
        ring = mix((10, 14, 30), (255, 255, 255), (1 - p) * 0.8)
        d.ellipse((x - r, y - r * 0.45, x + r, y + r * 0.45), outline=ring, width=3)
    # pin body
    d.ellipse((x - 22, yy - 70, x + 22, yy - 26), fill=(255, 77, 77))
    d.polygon([(x - 19, yy - 40), (x + 19, yy - 40), (x, yy)], fill=(255, 77, 77))
    d.ellipse((x - 9, yy - 57, x + 9, yy - 39), fill=WHITE)


# ---------------------------------------------------------------- scenes
class Renderer:
    """kinds: list like ["intro", "story", ..., ("quiz_q", "quiz_a",) "outro"] aligned with segments."""

    def __init__(self, script, segments, kinds, total, track, date_label):
        self.s = script
        self.segs = segments
        self.kinds = kinds
        self.total = total
        self.t = track
        self.date_label = date_label
        self.n = len(script["stories"])
        self.brand_acc = tuple(track.get("accent", GOLD))
        self.base = tuple(track.get("base", (8, 12, 28)))
        self.globe = Globe()
        self.particles = Particles()
        self.bounds = [0.0] + [seg["start"] - 0.2 for seg in segments[1:]] + [total]
        self.accents, k = [], 0
        for kind in kinds:
            if kind == "story":
                self.accents.append(ACCENTS.get(script["stories"][k]["category"], ACCENTS["WORLD"]))
                k += 1
            else:
                self.accents.append(self.brand_acc)
        self.story_index = []
        k = 0
        for kind in kinds:
            self.story_index.append(k if kind == "story" else None)
            if kind == "story":
                k += 1
        self.bgs = {}
        self._prep()

    def bg(self, accent):
        if accent not in self.bgs:
            self.bgs[accent] = make_background(accent, self.base)
        return self.bgs[accent]

    # ---- pre-render static text images
    def _strip(self, label, text, acc):
        lab = text_img(label, F(24, "ExtraBold"), acc)
        fnt = F(32, "Bold")
        lines = wrap(text.split(), fnt, 820)[:2]
        imgs = [text_img(" ".join(l), fnt, WHITE) for l in lines]
        w = max([lab.width] + [i.width for i in imgs]) + 60
        h = lab.height + sum(i.height + 6 for i in imgs) + 36
        card = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(card)
        d.rounded_rectangle((0, 0, w - 1, h - 1), 22, fill=(8, 10, 22, 200))
        d.rounded_rectangle((0, 0, 10, h - 1), 5, fill=acc + (255,))
        card.paste(lab, (34, 12), lab)
        y = 12 + lab.height + 8
        for im in imgs:
            card.paste(im, (34, y), im)
            y += im.height + 6
        return card

    def _prep(self):
        t = self.t
        self.brand = pill(t["brand"], F(32, "ExtraBold"), (255, 255, 255, 235),
                          fg=(12, 16, 32), padx=24, pady=12)
        self.date = text_img(self.date_label, F(30, "SemiBold"), MUTED)
        self.scene_imgs = []
        for i, st in enumerate(self.s["stories"]):
            acc = ACCENTS.get(st["category"], ACCENTS["WORLD"])
            words = st["headline"].upper().split()
            size = 76
            while True:
                fnt = F(size, "ExtraBold")
                lines = wrap(words, fnt, 900)
                if len(lines) <= 2 or size <= 56:
                    break
                size -= 6
            word_imgs, y = [], 0
            for line in lines[:3]:
                imgs = [text_img(w, fnt, WHITE) for w in line]
                lw = sum(im.width for im in imgs) + 18 * (len(imgs) - 1)
                x = (W - lw) / 2
                for im in imgs:
                    word_imgs.append((im, x, y))
                    x += im.width + 18
                y += int(size * 1.2)
            fact = None
            if st.get("key_fact"):
                num = text_img(st["key_fact"], ANTON(110), acc)
                lab = text_img(st.get("key_fact_label", "").upper()[:26], F(30, "Bold"), (220, 226, 240))
                w = max(num.width, lab.width) + 80
                h = num.height + lab.height + 60
                card = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                cd = ImageDraw.Draw(card)
                cd.rounded_rectangle((0, 0, w - 1, h - 1), 28, fill=(10, 12, 26, 215),
                                     outline=acc + (160,), width=3)
                card.paste(num, ((w - num.width) // 2, 22), num)
                card.paste(lab, ((w - lab.width) // 2, 22 + num.height + 10), lab)
                fact = card
            strip = None
            if t["style"] == "money" and st.get("impact"):
                strip = self._strip("₹  AAPKI JEB PAR ASAR", st["impact"], GOLD)
            elif t["style"] == "deep" and st.get("why"):
                strip = self._strip("KYUN ZAROORI HAI", st["why"], self.brand_acc)
            elif t["style"] == "exam" and st.get("exam_fact"):
                strip = self._strip("EXAM FACT", st["exam_fact"], self.brand_acc)
            self.scene_imgs.append({
                "cat": pill(st["category"], F(30, "ExtraBold"), acc + (255,), fg=(10, 12, 24),
                            padx=22, pady=10),
                "loc": pill(st["location"].upper(), F(32, "Bold"), (12, 16, 32, 210),
                            fg=WHITE, outline=acc + (255,)),
                "num": text_img(f"{i + 1}/{self.n}", ANTON(64), acc),
                "words": word_imgs, "lines_h": y, "fact": fact, "strip": strip,
            })
        acc = self.brand_acc
        self.intro = {
            "l1": text_img(t["intro_l1"], ANTON(96), WHITE),
            "l2": self._fit_anton(t["intro_l2"], 124, acc),
            "l3": pill(self.date_label, F(34, "Bold"), (255, 255, 255, 30), fg=WHITE),
        }
        self.outro = {
            "l1": self._fit_anton(t["outro_l1"], 124, acc),
            "l2": text_img(t["outro_l2"], F(36, "SemiBold"), WHITE),
            "l3": pill(t.get("handle", ""), F(40, "Bold"), acc + (255,), fg=(10, 12, 24)),
            "l4": text_img(t.get("outro_cta", ""), F(32, "Bold"), acc) if t.get("outro_cta") else None,
        }
        if "quiz" in self.s:
            self._prep_quiz()
        self._prep_captions()

    def _fit_anton(self, text, size, color):
        while ANTON(size).getlength(text) > 940 and size > 60:
            size -= 6
        return text_img(text, ANTON(size), color)

    def _prep_quiz(self):
        q, acc = self.s["quiz"], self.brand_acc
        self.quiz_title = pill("AAJ KA QUIZ", F(38, "ExtraBold"), acc + (255,), fg=(10, 12, 24))
        fnt = F(50, "ExtraBold")
        self.quiz_q = [text_img(" ".join(l), fnt, WHITE) for l in wrap(q["question"].split(), fnt, 900)[:4]]
        self.quiz_opts = {}
        for state in ("normal", "right", "wrong"):
            imgs = []
            for j, o in enumerate(q["options"]):
                bg = {"normal": (255, 255, 255, 26), "right": (34, 197, 94, 255),
                      "wrong": (255, 255, 255, 12)}[state]
                if state == "wrong" and j == q["answer_index"]:
                    bg = (34, 197, 94, 255)
                w, h = 900, 100
                im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                d = ImageDraw.Draw(im)
                d.rounded_rectangle((0, 0, w - 1, h - 1), 24, fill=bg,
                                    outline=acc + (180,) if state == "normal" else None, width=3)
                d.ellipse((22, 18, 86, 82), fill=acc + (255,))
                L = text_img("ABCD"[j], F(38, "ExtraBold"), (10, 12, 24))
                im.paste(L, (54 - L.width // 2, 50 - L.height // 2), L)
                col = WHITE if not (state == "wrong" and j != q["answer_index"]) else (150, 156, 175)
                ot = text_img(o, F(40, "Bold"), col)
                im.paste(ot, (112, 50 - ot.height // 2), ot)
                imgs.append(im)
            self.quiz_opts[state] = imgs

    def _prep_captions(self):
        self.captions = []  # (start, end, words, word_times)
        for seg in self.segs:
            words = seg["caption"].split()
            if not words:
                continue
            chunks, cur = [], []
            for w in words:
                cur.append(w)
                if len(cur) >= 4 or len(" ".join(cur)) > 24 or w[-1] in ".,?!":
                    chunks.append(cur)
                    cur = []
            if cur:
                chunks.append(cur)
            nr = len(words)
            wt = seg.get("words") or []
            nw = len(wt)

            def at(frac, seg=seg, wt=wt, nw=nw):
                if nw >= 3:
                    return seg["start"] + wt[min(nw - 1, int(frac * nw))]
                return seg["start"] + frac * seg["dur"]

            idx = 0
            for ch in chunks:
                a, b = idx / nr, (idx + len(ch)) / nr
                st, en = at(a), (at(b) if b < 1 else seg["start"] + seg["dur"])
                times = [at((idx + j) / nr) for j in range(len(ch))]
                self.captions.append((st, max(en, st + 0.3), ch, times))
                idx += len(ch)

    @lru_cache(maxsize=256)
    def caption_img(self, ci, hi):
        _, _, words, _ = self.captions[ci]
        fnt = F(54, "ExtraBold")
        imgs = [text_img(w, fnt, GOLD if j == hi else WHITE, stroke=5, stroke_fill=(0, 0, 0))
                for j, w in enumerate(words)]
        rows, cur, cw = [], [], 0
        for im in imgs:
            if cur and cw + im.width + 14 > 860:
                rows.append(cur)
                cur, cw = [], 0
            cur.append(im)
            cw += im.width + 14
        rows.append(cur)
        rh = max(im.height for im in imgs)
        h = rh * len(rows) + 10 * (len(rows) - 1)
        wmax = max(sum(i.width for i in r) + 14 * (len(r) - 1) for r in rows)
        img = Image.new("RGBA", (wmax, h), (0, 0, 0, 0))
        y = 0
        for r in rows:
            x = (wmax - (sum(i.width for i in r) + 14 * (len(r) - 1))) // 2
            for im in r:
                img.paste(im, (x, y), im)
                x += im.width + 14
            y += rh + 10
        return img

    # ---- per-frame
    def scene_at(self, t):
        for i in range(len(self.bounds) - 1):
            if t < self.bounds[i + 1]:
                return i, t - self.bounds[i]
        return len(self.bounds) - 2, t - self.bounds[-2]

    def _target(self, k, t):
        si = self.story_index[k]
        if si is None:
            return 18.0, (t * 35) % 360 - 180
        st = self.s["stories"][si]
        return st["lat"] * 0.85, st["lon"]

    def globe_center(self, i, lt, t):
        lat, lon = self._target(i, t)
        if i > 0 and lt < 0.9 and (self.story_index[i] is not None or self.story_index[i - 1] is not None):
            plat, plon = self._target(i - 1, self.bounds[i])
            e = ease_io(lt / 0.9)
            dl = ((lon - plon + 540) % 360) - 180
            lat, lon = plat + (lat - plat) * e, plon + dl * e
        if self.story_index[i] is not None:
            lon += math.sin(t * 0.7) * 2.5
        return lat, lon

    def frame(self, t):
        i, lt = self.scene_at(t)
        kind = self.kinds[i]
        acc = self.accents[i]
        bg = self.bg(acc)
        if i > 0 and lt < TR and self.accents[i - 1] != acc:
            frame = Image.blend(self.bg(self.accents[i - 1]), bg, ease_io(lt / TR))
            acc_now = mix(self.accents[i - 1], acc, ease_io(lt / TR))
        else:
            frame = bg.copy()
            acc_now = acc
        d = ImageDraw.Draw(frame)
        self.particles.draw(d, t, acc_now)

        lat0, lon0 = self.globe_center(i, lt, t)
        panel_mode = self.s.get("visual") == "panel"
        if not panel_mode:
            gimg = self.globe.render(lat0, lon0, acc)
            gs = Globe.SIZE
            dim = 0.25 if kind in ("quiz_q", "quiz_a") else 1.0
            paste(frame, gimg, GLOBE_C[0] - gs / 2, GLOBE_C[1] - gs / 2, dim)
        if panel_mode and kind in ("intro", "outro") and self.s.get(kind + "_panel"):
            from .panels import make_panel
            pa = ease_out(lt / 0.5)
            pimg = make_panel(self.s[kind + "_panel"], acc, min(1.0, lt / 2.5))
            paste(frame, pimg, (W - pimg.width) / 2, 300 + (1 - pa) * 40, pa * 0.95)

        if kind == "story":
            self.draw_story(frame, d, self.story_index[i], lt, lat0, lon0)
        elif kind == "intro":
            self.draw_intro(frame, lt)
        elif kind == "outro":
            self.draw_outro(frame, lt)
        else:
            self.draw_quiz(frame, d, kind, i, lt, t)

        # header
        paste(frame, self.brand, 60, 120)
        paste(frame, self.date, W - 60 - self.date.width, 132)
        n, x0, gap = self.n, 60, 12
        sw = (W - 120 - gap * (n - 1)) / n
        cur = self.story_index[i]
        after = cur is None and i > 0
        for k in range(n):
            x = x0 + k * (sw + gap)
            d.rounded_rectangle((x, 210, x + sw, 218), 4, fill=(45, 52, 78))
            if cur is not None and k == cur:
                p = min(1, max(0, (t - self.bounds[i]) / (self.bounds[i + 1] - self.bounds[i])))
                d.rounded_rectangle((x, 210, x + max(8, sw * p), 218), 4,
                                    fill=ACCENTS.get(self.s["stories"][k]["category"], GOLD))
            elif (cur is not None and k < cur) or after:
                d.rounded_rectangle((x, 210, x + sw, 218), 4,
                                    fill=ACCENTS.get(self.s["stories"][k]["category"], GOLD))
        d.rectangle((0, 0, W * t / self.total, 7), fill=acc_now)

        for ci, (st, en, words, times) in enumerate(self.captions):
            if st <= t < en:
                hi = max(j for j, tt in enumerate(times) if tt <= t) if times[0] <= t else 0
                img = self.caption_img(ci, hi)
                pop = ease_out((t - st) / 0.12)
                paste(frame, img, (W - img.width) / 2, 1478 + (1 - pop) * 18, 0.4 + 0.6 * pop)
                break
        return frame

    def draw_story(self, frame, d, k, lt, lat0, lon0):
        st, im = self.s["stories"][k], self.scene_imgs[k]
        a_in = ease_out((lt - 0.15) / 0.4)
        if self.n > 1:
            paste(frame, im["num"], 70, 270 + (1 - a_in) * -20, a_in)
        if self.s.get("visual") == "panel" and st.get("panel"):
            from .panels import make_panel
            pa = ease_out(lt / 0.5)
            si_ = self.story_index.index(k)
            dur = max(1.0, self.bounds[si_ + 1] - self.bounds[si_])
            pimg = make_panel(st["panel"], ACCENTS.get(st["category"], GOLD), min(1.0, max(0.0, (lt - 0.3) / min(4.0, dur * 0.35))))
            paste(frame, pimg, (W - pimg.width) / 2, 310 + (1 - pa) * 40, pa)
        else:
            x, y, v = project(np.array([st["lat"]]), np.array([st["lon"]]), lat0, lon0, GLOBE_R)
            if v[0] > 0.1:
                draw_pin(frame, d, GLOBE_C[0] + x[0], GLOBE_C[1] + y[0], lt, (255, 77, 77))
        a = ease_out((lt - 0.55) / 0.35)
        paste(frame, im["loc"], (W - im["loc"].width) / 2, 925 + (1 - a) * 30, a)
        a = ease_out((lt - 0.3) / 0.3)
        paste(frame, im["cat"], (W - im["cat"].width) / 2, 1010 + (1 - a) * 20, a)
        for j, (wimg, x0, y0) in enumerate(im["words"]):
            p = ease_out((lt - 0.45 - j * 0.07) / 0.3)
            paste(frame, wimg, x0, 1085 + y0 + (1 - p) * 40, p)
        if im["fact"] is not None:
            p = back_out((lt - 1.3) / 0.45)
            if p > 0:
                c = im["fact"]
                paste(frame, c, W - c.width - 60, 690 + (1 - p) * 60, min(1, p))
        if im["strip"] is not None:
            p = ease_out((lt - 2.2) / 0.4)
            c = im["strip"]
            paste(frame, c, (W - c.width) / 2 + (1 - p) * 80, 1085 + im["lines_h"] + 4, p)

    def draw_intro(self, frame, lt):
        im = self.intro
        p1 = ease_out(lt / 0.4)
        p2 = back_out((lt - 0.2) / 0.5)
        p3 = ease_out((lt - 0.5) / 0.4)
        paste(frame, im["l1"], (W - im["l1"].width) / 2, 990 + (1 - p1) * 40, p1)
        if p2 > 0:
            paste(frame, im["l2"], (W - im["l2"].width) / 2, 1110 + (1 - p2) * 60, min(1, p2))
        paste(frame, im["l3"], (W - im["l3"].width) / 2, 1290, p3)

    def draw_outro(self, frame, lt):
        im = self.outro
        p1 = back_out(lt / 0.5)
        p2 = ease_out((lt - 0.3) / 0.4)
        p3 = back_out((lt - 0.5) / 0.5)
        if p1 > 0:
            paste(frame, im["l1"], (W - im["l1"].width) / 2, 980 + (1 - p1) * 60, min(1, p1))
        paste(frame, im["l2"], (W - im["l2"].width) / 2, 1140, p2)
        if p3 > 0:
            paste(frame, im["l3"], (W - im["l3"].width) / 2, 1215 + (1 - p3) * 40, min(1, p3))
        if im["l4"] is not None:
            paste(frame, im["l4"], (W - im["l4"].width) / 2, 1330, ease_out((lt - 0.9) / 0.4))

    def draw_quiz(self, frame, d, kind, i, lt, t):
        q = self.s["quiz"]
        # quiz scenes start at the first quiz segment
        q0 = self.kinds.index("quiz_q")
        lq = t - self.bounds[q0]
        paste(frame, self.quiz_title, (W - self.quiz_title.width) / 2, 290, ease_out(lq / 0.3))
        y = 400
        for j, im in enumerate(self.quiz_q):
            p = ease_out((lq - 0.15 - j * 0.08) / 0.3)
            paste(frame, im, (W - im.width) / 2, y + (1 - p) * 30, p)
            y += im.height + 14
        y = max(y + 40, 700)
        reveal = kind == "quiz_a"
        state = "wrong" if reveal else "normal"
        for j in range(4):
            im = self.quiz_opts[state][j]
            p = ease_out((lq - 0.6 - j * 0.15) / 0.35)
            if reveal and j == q["answer_index"]:
                pulse = 1 + 0.03 * math.sin(lt * 10) * max(0, 1 - lt)
                im = im.resize((int(im.width * pulse), int(im.height * pulse)))
            paste(frame, im, (W - im.width) / 2 + (1 - p) * 60, y + j * 120, p)
        if not reveal:
            # countdown ring during the pause before the answer
            seg_end = self.bounds[i + 1]
            remain = seg_end - t
            if remain < 3.2:
                cx, cy, r = W / 2, y + 4 * 120 + 70, 54
                frac = max(0.0, remain / 3.2)
                d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(60, 66, 92), width=10)
                d.arc((cx - r, cy - r, cx + r, cy + r), -90, -90 + 360 * frac,
                      fill=self.brand_acc, width=10)
                num = text_img(str(max(1, math.ceil(remain))), ANTON(60), WHITE)
                paste(frame, num, cx - num.width / 2, cy - num.height / 2)


def render_video(script, segments, kinds, total, audio_path, track, date_label, out_path,
                 preview_times=None):
    r = Renderer(script, segments, kinds, total, track, date_label)
    if preview_times:
        paths = []
        for t in preview_times:
            p = out_path.replace(".mp4", f"_t{t:05.1f}.png")
            r.frame(t).save(p)
            paths.append(p)
        return paths
    nframes = int(total * FPS)
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", audio_path,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(nframes):
        proc.stdin.write(r.frame(f / FPS).tobytes())
        if f % (FPS * 10) == 0:
            print(f"  rendered {f / FPS:5.1f}s / {total:.1f}s")
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed")
    return out_path
