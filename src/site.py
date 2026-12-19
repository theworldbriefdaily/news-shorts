"""Builds docs/index.html: a free 'link in bio' page (GitHub Pages) with
today's stories, sources, quiz answers and your affiliate recommendations."""
import html
import json
import os

E = html.escape


def _products(settings, cats):
    items = [p for p in settings.get("affiliate_products", []) if p.get("url", "").startswith("http")]

    def score(p):
        t = p.get("topics", [])
        return (0 if (set(t) & cats) else 1 if "*" in t else 2)
    return sorted(items, key=score)


def build(root, settings, scripts, now):
    docs = os.path.join(root, "docs")
    os.makedirs(docs, exist_ok=True)
    data_path = os.path.join(docs, "data.json")
    try:
        with open(data_path, encoding="utf-8") as f:
            archive = json.load(f)
    except FileNotFoundError:
        archive = []

    day = now.strftime("%Y-%m-%d")
    if scripts:
        entry = {"date": day, "label": now.strftime("%d %b %Y"), "tracks": {}}
        for name, sc in scripts.items():
            if not sc:
                continue
            entry["tracks"][name] = {
                "title": sc["title"].replace("#Shorts", "").strip(),
                "stories": [{k: s.get(k, "") for k in ("headline", "location", "category", "impact",
                                                        "exam_fact", "caption", "source_name",
                                                        "source_link")} for s in sc["stories"]],
                "quiz": sc.get("quiz"),
            }
        archive = [a for a in archive if a["date"] != day]
        archive.insert(0, entry)
        archive = archive[:14]
        with open(data_path, "w", encoding="utf-8") as f:
            json.dump(archive, f, ensure_ascii=False, indent=1)

    cats = set()
    if archive:
        for t in archive[0]["tracks"].values():
            cats |= {s["category"] for s in t["stories"]}
    prods = _products(settings, cats)

    def product_html(track):
        ps = [p for p in prods if track in p.get("tracks", [track])]
        if not ps:
            return "<p class='muted'>Recommendations jald aa rahe hain.</p>"
        return "".join(
            f"<a class='prod' href='{E(p['url'])}' target='_blank' rel='sponsored noopener'>"
            f"<b>{E(p['name'])}</b><span>{E(p.get('note', ''))}</span></a>" for p in ps)

    days = []
    for a in archive:
        parts = []
        for name, label in (("instagram", "Current Affairs"), ("youtube", "Duniya aur Paisa")):
            t = a["tracks"].get(name)
            if not t:
                continue
            li = []
            for s in t["stories"]:
                extra = s.get("exam_fact") and f"<i>Exam fact: {E(s['exam_fact'])}</i>" or \
                    s.get("impact") and f"<i>Asar: {E(s['impact'])}</i>" or ""
                li.append(f"<li><b>{E(s['headline'])}</b> <small>({E(s['location'])})</small>"
                          f"<p>{E(s['caption'])}</p>{extra}"
                          f"<a href='{E(s['source_link'])}' target='_blank' rel='noopener'>"
                          f"Source: {E(s['source_name'])}</a></li>")
            q = t.get("quiz")
            quiz = ""
            if q:
                opts = "".join(f"<li>{'ABCD'[i]}. {E(o)}</li>" for i, o in enumerate(q["options"]))
                quiz = (f"<div class='quiz'><b>Quiz:</b> {E(q['question'])}<ol>{opts}</ol>"
                        f"<details><summary>Answer dekho</summary>Option {'ABCD'[q['answer_index']]}: "
                        f"{E(q['options'][q['answer_index']])}</details></div>")
            parts.append(f"<h3>{label}</h3><ol class='stories'>{''.join(li)}</ol>{quiz}")
        days.append(f"<section class='day'><h2>{E(a['label'])}</h2>{''.join(parts)}</section>")

    page = f"""<!doctype html><html lang="hi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(settings.get('site_title', 'Links'))}</title>
<style>
body{{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#0b1020;color:#e8ecf7}}
main{{max-width:680px;margin:auto;padding:20px}}
h1{{font-size:24px;margin:8px 0 4px}} h2{{font-size:18px;color:#ffc53d;margin:28px 0 6px}}
h3{{font-size:15px;color:#22d3ee;margin:16px 0 6px;text-transform:uppercase;letter-spacing:.05em}}
.muted,small{{color:#9aa4bf}} a{{color:#7cc4ff}}
.grid{{display:grid;gap:10px}}
.prod{{display:block;padding:14px 16px;border-radius:14px;background:#151c33;border:1px solid #26304f;
text-decoration:none;color:#fff}} .prod span{{display:block;color:#9aa4bf;font-size:14px;margin-top:2px}}
.stories{{padding-left:20px}} .stories li{{margin-bottom:14px}} .stories p{{margin:4px 0;color:#c9d1e6}}
.stories i{{display:block;color:#ffc53d;font-style:normal;font-size:14px;margin-bottom:2px}}
.quiz{{background:#151c33;border-radius:14px;padding:14px 16px}} details{{margin-top:6px;color:#22c55e}}
footer{{margin:40px 0 20px;font-size:12px;color:#7d87a3}}
</style></head><body><main>
<h1>{E(settings.get('site_title', ''))}</h1>
<p class="muted">Roz ki world news, simple Hinglish mein. Exam aspirants aur curious logon ke liye.</p>
<h2>Exam preparation ke liye</h2><div class="grid">{product_html('instagram')}</div>
<h2>Duniya aur aapka paisa</h2><div class="grid">{product_html('youtube')}</div>
{''.join(days)}
<footer>{E(settings.get('affiliate_disclosure', '')) + '<br>' if prods else ''}
Ye content sirf jaankari ke liye hai, investment advice nahi. Har khabar ka source upar diya gaya hai.<br>Videos on <a href="https://www.youtube.com/channel/UCuACLl6hbknETsQZRjOhpxA">YouTube</a>. This site and our tools use YouTube API Services; see the <a href="https://www.youtube.com/t/terms">YouTube Terms of Service</a> and the <a href="http://www.google.com/policies/privacy">Google Privacy Policy</a>.<br><a href="https://github.com/theworldbriefdaily/news-shorts/blob/main/PRIVACY.md">Privacy Policy</a> &middot; <a href="https://github.com/theworldbriefdaily/news-shorts/blob/main/TERMS.md">Terms of Service</a></footer>
</main></body></html>"""
    with open(os.path.join(docs, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    print(f"  link page updated ({len(prods)} products, {len(archive)} days)")
