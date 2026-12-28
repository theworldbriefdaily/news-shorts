"""Cover / thumbnail image (1080x1920 JPEG) for Shorts and Reels: big headline, brand, date."""
import re
from PIL import Image, ImageDraw
from .render import ANTON, F, WHITE, MUTED


def _wrap(d, text, font, width):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def make_cover(script, track, date_label, out_path):
    W, H = 1080, 1920
    base = tuple(track.get("base", (8, 12, 28)))
    acc = tuple(track.get("accent", (255, 197, 61)))
    img = Image.new("RGB", (W, H), base)
    px = ImageDraw.Draw(img)
    for y in range(H):  # vertical gradient toward the accent colour at the bottom
        k = (y / H) ** 2 * 0.35
        px.line([(0, y), (W, y)], fill=tuple(int(b + (a - b) * k) for b, a in zip(base, acc)))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 16], fill=acc)

    brand = track.get("brand", "PLANET WISE")
    f = F(40, "ExtraBold")
    bw = d.textlength(brand, font=f) + 70
    d.rounded_rectangle([60, 90, 60 + bw, 170], 40, fill=WHITE)
    d.text((95, 106), brand, font=f, fill=base)
    d.text((W - 60 - d.textlength(date_label, font=F(38)), 108), date_label, font=F(38), fill=MUTED)

    title = re.sub(r"#\w+", "", script["title"]).strip()
    size = 190
    while size > 90:
        fo = ANTON(size)
        lines = _wrap(d, title.upper(), fo, W - 140)
        if len(lines) <= 5:
            break
        size -= 10
    fo = ANTON(size)
    lh = int(size * 1.12)
    y = 330
    for i, ln in enumerate(lines):
        d.text((70, y), ln, font=fo, fill=acc if i == len(lines) - 1 else WHITE)
        y += lh

    y += 50
    fs = F(46, "Bold")
    for s in (script["stories"][:3] if len(script["stories"]) > 1 else []):
        for j, ln in enumerate(_wrap(d, s["headline"], fs, W - 220)[:2]):
            if j == 0:
                d.ellipse([70, y + 16, 94, y + 40], fill=acc)
            d.text((120, y), ln, font=fs, fill=WHITE)
            y += 66
        y += 22

    handle = track.get("handle", "@planetwisedaily")
    f2 = F(54, "ExtraBold")
    d.rounded_rectangle([60, H - 260, W - 60, H - 150], 55, fill=acc)
    tw = d.textlength("FOLLOW  " + handle, font=f2)
    d.text(((W - tw) / 2, H - 238), "FOLLOW  " + handle, font=f2, fill=base)
    img.save(out_path, "JPEG", quality=90)
    return out_path
