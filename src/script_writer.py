"""Turn today's headlines into a Hinglish Shorts script using the Gemini API (free tier).

Two styles:
  money -> YouTube: world news explained through its effect on money, prices and jobs
  exam  -> Instagram: exam-oriented current affairs + an MCQ quiz
"""
import copy
import json
import os
import time

import requests

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

CATEGORIES = ["WORLD", "POLITICS", "ECONOMY", "SCIENCE", "TECH", "CLIMATE",
              "HEALTH", "SPORTS", "SPACE", "CULTURE", "DIPLOMACY", "DISASTER"]

SEG = {
    "type": "object",
    "properties": {"narration": {"type": "string"}, "caption": {"type": "string"}},
    "required": ["narration", "caption"],
}

STORY = {
    "type": "object",
    "properties": {
        "source_index": {"type": "integer"},
        "category": {"type": "string", "enum": CATEGORIES},
        "location": {"type": "string"},
        "lat": {"type": "number"},
        "lon": {"type": "number"},
        "headline": {"type": "string"},
        "key_fact": {"type": "string"},
        "key_fact_label": {"type": "string"},
        "narration": {"type": "string"},
        "caption": {"type": "string"},
    },
    "required": ["source_index", "category", "location", "lat", "lon", "headline",
                 "key_fact", "key_fact_label", "narration", "caption"],
}

BASE = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "description": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "hook": SEG,
        "stories": {"type": "array", "items": STORY},
        "outro": SEG,
    },
    "required": ["title", "description", "tags", "hook", "stories", "outro"],
}


def schema_for(style):
    s = copy.deepcopy(BASE)
    st = s["properties"]["stories"]["items"]
    if style == "money":
        st["properties"]["impact"] = {"type": "string"}
        st["required"].append("impact")
    elif style == "deep":
        st["properties"]["why"] = {"type": "string"}
        st["required"].append("why")
    else:
        st["properties"]["exam_fact"] = {"type": "string"}
        st["required"].append("exam_fact")
        s["properties"]["quiz"] = {
            "type": "object",
            "properties": {
                "question": {"type": "string"},
                "options": {"type": "array", "items": {"type": "string"}},
                "answer_index": {"type": "integer"},
                "narration": {"type": "string"},
                "caption": {"type": "string"},
            },
            "required": ["question", "options", "answer_index", "narration", "caption"],
        }
        s["required"].append("quiz")
    return s


COMMON_RULES = """
STRICT ACCURACY RULES:
- Use ONLY facts present in the given title/summary. Never invent numbers, names, quotes or causes.
- If something is a claim by one side, say so ("X ka kehna hai ki...").
- Stay neutral; no opinions about parties, leaders or countries.
- Write everything in your own words; do not copy sentences from the source.

LANGUAGE:
- "narration" fields: spoken Hinglish written in DEVANAGARI script, keeping common English words
  in English letters (e.g. "Ukraine", "AI", "inflation", "deal", "record").
- "caption" fields: the SAME content in ROMAN Hinglish (Latin letters) for on-screen subtitles.

COMMON FIELDS:
- stories[].headline: 3-7 words, punchy, Roman Hinglish or English, no emojis.
- stories[].key_fact: a short number FROM THE SOURCE (e.g. "1,350", "15 deg C", "$2 bn"), max 10
  characters; "" if the source has no number. key_fact_label: 2-4 words explaining it.
- stories[].location: "City, Country" or "Country". lat/lon: approximate coordinates of it.
- stories[].source_index: index of the headline used.
- title: catchy Hinglish title, max 80 characters, ending with " #Shorts".
- description: 2-3 Hinglish lines summarising the stories (no links).
- tags: 8-12 relevant lowercase tags.
"""

MONEY = """You write scripts for "{brand}", a YouTube Shorts channel that explains the day's WORLD news
to Indian viewers through one lens: "iska aapke paise, naukri aur kharche par kya asar ho sakta hai?"

Today's date: {date}

Pick the {n} stories with the clearest link to economy, trade, prices, jobs, technology, energy,
business or markets (global events that matter to an Indian middle-class viewer). Different regions.
Skip crime, gossip and graphic violence.

EXTRA RULES:
- NO investment advice: never say buy/sell/invest, never name stocks, funds, crypto or brokers.
- Effects on India/people are possibilities, so use cautious words ("ho sakta hai", "asar pad sakta hai").
{rules}
STYLE FIELDS:
- hook.narration: max 14 words, curious tone, e.g. "Duniya ki ye {n} khabrein aapki jeb par asar daal sakti hain!"
- stories[].narration: 28-40 words: what happened (from source) + why it can matter for money/prices/jobs.
- stories[].impact: max 55 characters, Roman Hinglish, the money angle in short
  (e.g. "Petrol-diesel ke daam par asar ho sakta hai").
- outro.narration: max 14 words, ask to subscribe for daily world + money news.

HEADLINES (index, source, title -- summary):
{headlines}
"""

DEEP = """You write scripts for "{brand}", a Shorts channel that explains ONE important world story
per video, in depth, for Indian viewers: what happened, the background, and why it matters.

Today's date: {date}

Pick the {n} single story that is most important and most explainable (international relations, economy,
science, technology, climate, health, space, major records). Skip crime, gossip and graphic violence.
{rules}
STYLE FIELDS:
- hook.narration: max 16 words, a curious question or surprising angle about THIS story (no clickbait lies).
- stories[0].narration: 80-100 words, structured as: what happened (from source) -> background/context
  that is well established -> why it matters (for the world / India, using cautious words like
  "ho sakta hai") -> one thing to watch next. Do not invent facts beyond the source.
- stories[0].why: max 60 characters, Roman Hinglish, the one-line "why it matters".
- NO investment advice: never say buy/sell/invest, never name stocks, funds, crypto or brokers.
- outro.narration: max 14 words, ask viewers to follow/subscribe for one explained story every day
  (do not mention 'reel', 'Instagram' or 'link in bio').

HEADLINES (index, source, title -- summary):
{headlines}
"""

EXAM = """You write scripts for "{brand}", an Instagram Reels page that gives Indian competitive-exam
aspirants (UPSC, SSC, banking, state PSC) the day's most exam-relevant INTERNATIONAL current affairs.

Today's date: {date}

Pick the {n} stories most likely to be asked in exams: international organisations and their
reports/indices, summits and agreements, elections and appointments of world leaders, India's
foreign relations, science/space/health milestones, environment and climate, major records.
Different regions. Skip crime, gossip and graphic violence.
{rules}
STYLE FIELDS:
- hook.narration: max 14 words, e.g. "Exam ke liye aaj ke {n} international current affairs, dhyan se suniye!"
- stories[].narration: 24-34 words: the news (from source) explained simply.
- stories[].exam_fact: max 70 characters, one STATIC GK fact linked to the story that is very
  well established (e.g. "WMO HQ: Geneva | Founded: 1950"). If unsure of any detail, use a fact
  that comes from the source instead. English or Roman Hinglish.
- quiz: one MCQ about today's stories, answerable from the video. 4 short options (max 28 chars each),
  answer_index 0-3. quiz.narration (Devanagari Hinglish) reads the question and the four options as
  "option A ..., option B ...". quiz.caption: Roman version of the question only.
- outro.narration: max 14 words, ask to save this video and follow/subscribe for daily current affairs (do not mention 'reel', 'Instagram' or 'link in bio').

HEADLINES (index, source, title -- summary):
{headlines}
"""


def _call(model, prompt, schema, api_key):
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.6,
            "responseMimeType": "application/json",
            "responseSchema": schema,
        },
    }
    r = requests.post(API.format(model=model), json=body, timeout=150,
                      headers={"x-goog-api-key": api_key, "Content-Type": "application/json"})
    if r.status_code != 200:
        raise RuntimeError(f"{model}: HTTP {r.status_code} {r.text[:300]}")
    data = r.json()
    text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
    return json.loads(text)


def _validate(script, candidates, n, style):
    stories = [s for s in script.get("stories", [])
               if 0 <= int(s.get("source_index", -1)) < len(candidates)
               and len(s.get("narration", "")) > 20]
    if len(stories) < (1 if n == 1 else max(2, n - 1)):
        raise ValueError(f"only {len(stories)} usable stories")
    for s in stories:
        s["lat"] = max(-80.0, min(80.0, float(s["lat"])))
        s["lon"] = ((float(s["lon"]) + 180) % 360) - 180
        s["key_fact"] = (s.get("key_fact") or "")[:12]
        s["impact"] = (s.get("impact") or "")[:70]
        s["exam_fact"] = (s.get("exam_fact") or "")[:80]
        s["why"] = (s.get("why") or "")[:70]
        src = candidates[int(s["source_index"])]
        s["source_title"], s["source_name"], s["source_link"] = src["title"], src["source"], src["link"]
        s["key"] = src["key"]
    script["stories"] = stories[:n]
    if style == "exam":
        q = script.get("quiz") or {}
        opts = [o.strip()[:34] for o in q.get("options", [])][:4]
        if len(opts) != 4 or not (0 <= int(q.get("answer_index", -1)) < 4):
            raise ValueError("bad quiz")
        q["options"] = opts
    title = script["title"].strip()
    if "#shorts" not in title.lower():
        title = title[:90] + " #Shorts"
    script["title"] = title[:100]
    return script


def write_script(candidates, settings, track, date_str):
    api_key = os.environ["GEMINI_API_KEY"]
    n, style = track["stories"], track["style"]
    lines = [f"[{i}] ({c['source']}) {c['title']} -- {c['summary'][:260]}"
             for i, c in enumerate(candidates)]
    tmpl = {"money": MONEY, "deep": DEEP}.get(style, EXAM)
    prompt = tmpl.format(brand=track["brand"], date=date_str, n=n, rules=COMMON_RULES,
                         headlines="\n".join(lines))
    schema = schema_for(style)
    last = None
    for model in settings["gemini_models"]:
        for attempt in range(2):
            try:
                print(f"  asking {model} (try {attempt + 1})")
                return _validate(_call(model, prompt, schema, api_key), candidates, n, style)
            except Exception as e:
                last = e
                print(f"  ! {e}")
                time.sleep(8)
    raise RuntimeError(f"All Gemini models failed: {last}")
