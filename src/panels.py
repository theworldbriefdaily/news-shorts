"""Picture panels used instead of the globe (script["visual"] == "panel").
Only drawn graphics: maps, timelines and source cards. No photos of people."""
from PIL import Image, ImageDraw
from .render import F, WHITE

PW, PH = 920, 600
S = 2  # supersample


def _wrap(d, text, fnt, width):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=fnt) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _base(acc):
    img = Image.new("RGBA", (PW * S, PH * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, PW * S - 1, PH * S - 1), 36 * S, fill=(14, 20, 40, 215), outline=tuple(acc) + (255,), width=3 * S)
    return img, d


def _sx(v):
    return int(v * S)


def _route(spec, acc, p):
    img, d = _base(acc)
    d.rounded_rectangle((_sx(30), _sx(60), _sx(450), _sx(540)), _sx(60), fill=(30, 58, 110, 255))
    d.rounded_rectangle((_sx(470), _sx(60), _sx(890), _sx(540)), _sx(60), fill=(20, 84, 64, 255))
    d.text((_sx(60), _sx(80)), spec.get("left", "INDIA"), font=F(S * 36, "ExtraBold"), fill=(170, 200, 255, 255))
    d.text((_sx(500), _sx(80)), spec.get("right", "BANGLADESH"), font=F(S * 36, "ExtraBold"), fill=(150, 235, 190, 255))
    for y in range(60, 540, 28):
        d.line((_sx(460), _sx(y), _sx(460), _sx(y + 14)), fill=(255, 255, 255, 200), width=_sx(4))
    L, R = spec["nodes_left"], spec["nodes_right"]
    pts = [(x, y) for _, x, y in L]
    total = len(pts) - 1
    k = min(total, p * total)
    for i in range(total):
        f = max(0.0, min(1.0, k - i))
        if f <= 0:
            break
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        d.line((_sx(x0), _sx(y0), _sx(x0 + (x1 - x0) * f), _sx(y0 + (y1 - y0) * f)), fill=tuple(acc) + (255,), width=_sx(7))
    rp = [(L[-1][1], L[-1][2])] + [(x, y) for _, x, y in R]
    for i in range(len(rp) - 1):
        (x0, y0), (x1, y1) = rp[i], rp[i + 1]
        n = 10
        for j in range(0, n, 2):
            a, b = j / n, (j + 1) / n
            d.line((_sx(x0 + (x1 - x0) * a), _sx(y0 + (y1 - y0) * a), _sx(x0 + (x1 - x0) * b), _sx(y0 + (y1 - y0) * b)),
                   fill=(210, 220, 240, 255), width=_sx(5))
    f_lab = F(S * 32, "Bold")
    for lab, x, y in L + R:
        d.ellipse((_sx(x - 11), _sx(y - 11), _sx(x + 11), _sx(y + 11)), fill=(255, 255, 255, 255))
        w = d.textlength(lab, font=f_lab)
        tx = x + 18
        if x <= 460 and (x > 400 or tx + w / S > 450):
            tx = x - 18 - w / S
        elif tx + w / S > 890:
            tx = x - 18 - w / S
        d.text((_sx(tx), _sx(y - 21)), lab, font=f_lab, fill=(255, 255, 255, 255))
    g = max(0.0, min(1.0, (p - 0.75) / 0.25))
    if g > 0:
        gx, gy = 460, spec.get("gate_y", L[-1][2])
        r = int(46 * g)
        d.ellipse((_sx(gx - r), _sx(gy - r), _sx(gx + r), _sx(gy + r)), fill=(230, 57, 70, 255), outline=(255, 255, 255, 255), width=_sx(4))
        d.line((_sx(gx - r * 0.5), _sx(gy - r * 0.5), _sx(gx + r * 0.5), _sx(gy + r * 0.5)), fill=WHITE + (255,), width=_sx(9))
        d.line((_sx(gx - r * 0.5), _sx(gy + r * 0.5), _sx(gx + r * 0.5), _sx(gy - r * 0.5)), fill=WHITE + (255,), width=_sx(9))
        t = spec.get("gate_text", "GATE SHUT")
        f2 = F(S * 30, "ExtraBold")
        w = d.textlength(t, font=f2) / S
        d.rounded_rectangle((_sx(gx - w / 2 - 16), _sx(gy + 62), _sx(gx + w / 2 + 16), _sx(gy + 112)), _sx(14), fill=(230, 57, 70, 255))
        d.text((_sx(gx - w / 2), _sx(gy + 68)), t, font=f2, fill=WHITE + (255,))
    return img


def _timeline(spec, acc, p):
    img, d = _base(acc)
    items = spec["items"]
    n = len(items)
    top, step = 60, min(140, (PH - 100) / max(1, n))
    d.line((_sx(70), _sx(top + 10), _sx(70), _sx(top + step * (n - 1) + 10)), fill=(70, 82, 120, 255), width=_sx(5))
    fd, ft = F(S * 34, "ExtraBold"), F(S * 34, "Bold")
    for i, (date, text) in enumerate(items):
        f = max(0.0, min(1.0, p * n - i))
        if f <= 0:
            continue
        y = top + i * step
        hot = i == n - 1
        col = (230, 57, 70) if hot else tuple(acc)
        r = 17 if hot else 13
        d.ellipse((_sx(70 - r), _sx(y + 10 - r), _sx(70 + r), _sx(y + 10 + r)), fill=col + (255,))
        d.text((_sx(110), _sx(y - 12)), date, font=fd, fill=col + (255,))
        for j, ln in enumerate(_wrap(d, text, ft, _sx(780))[:2]):
            d.text((_sx(110), _sx(y + 28 + j * 40)), ln, font=ft, fill=(255, 255, 255, int(255 * min(1, f * 1.5))))
    return img


def _cards(spec, acc, p):
    img, d = _base(acc)
    items = spec["items"]
    n = len(items)
    ch = (PH - 40 - 12 * (n - 1)) / n
    fo, ft = F(S * 24, "ExtraBold"), F(S * 29, "Bold")
    for i, (outlet, text) in enumerate(items):
        f = max(0.0, min(1.0, p * n * 1.2 - i))
        if f <= 0:
            continue
        y = 20 + i * (ch + 12) + (1 - f) * 40
        a = int(255 * f)
        d.rounded_rectangle((_sx(30), _sx(y), _sx(PW - 30), _sx(y + ch)), _sx(24), fill=(28, 38, 70, a), outline=tuple(acc) + (a,), width=_sx(2))
        ow = d.textlength(outlet, font=fo) / S + 32
        d.rounded_rectangle((_sx(52), _sx(y + 10), _sx(52 + ow), _sx(y + 48)), _sx(21), fill=tuple(acc) + (a,))
        d.text((_sx(68), _sx(y + 13)), outlet, font=fo, fill=(10, 14, 30, a))
        for j, ln in enumerate(_wrap(d, text, ft, _sx(PW - 110))[:2]):
            d.text((_sx(52), _sx(y + 54 + j * 35)), ln, font=ft, fill=(255, 255, 255, a))
    return img


_cache = {}


def make_panel(spec, acc, p):
    q = round(max(0.0, min(1.0, p)) * 24) / 24
    key = (id(spec), tuple(acc), q)
    if key not in _cache:
        fn = {"route": _route, "timeline": _timeline, "cards": _cards}[spec["type"]]
        _cache[key] = fn(spec, tuple(acc), q).resize((PW, PH), Image.LANCZOS)
    return _cache[key]
