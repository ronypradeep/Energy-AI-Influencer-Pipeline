from dotenv import load_dotenv
load_dotenv()
import os
import json
import time
import hashlib
import feedparser
import requests
from datetime import datetime, timedelta
from pathlib import Path
from apscheduler.schedulers.blocking import BlockingScheduler

ROOT = Path.home() / "ai_energy_reels"
ROOT.mkdir(parents=True, exist_ok=True)
STATE = ROOT / "state.json"
TOKEN_FILE = ROOT / ".ig_token"
LOG = ROOT / "run.log"

FEEDS = [
    "https://feeds.reuters.com/reuters/businessNews",
    "https://www.eetimes.com/feed/",
    "https://spectrum.ieee.org/feeds/feed.rss",
    "https://oilprice.com/rss/main",
]

LLM_BASE = os.environ["LLM_BASE"]
LLM_KEY = os.environ["LLM_KEY"]
LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")

HEYGEN_KEY = os.environ["HEYGEN_API_KEY"]
HEYGEN_AVATAR = os.environ["HEYGEN_AVATAR_ID"]
HEYGEN_VOICE = os.environ["HEYGEN_VOICE_ID"]

IG_TOKEN = os.environ.get("IG_ACCESS_TOKEN", "")
IG_USER = os.environ["IG_USER_ID"]
IG_HOST = "https://graph.instagram.com/v25.0"

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")

LANGS = ["es", "hi", "ar"]


def log(msg):
    line = f"{datetime.utcnow().isoformat()} {msg}"
    with open(LOG, "a") as f:
        f.write(line + "\n")
    print(line)


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"seen": [], "last_run": None, "pending": None}


def save_state(s):
    STATE.write_text(json.dumps(s, indent=2))


def llm(prompt, system="You are a precise assistant. Output only valid JSON."):
    r = requests.post(
        f"{LLM_BASE}/chat/completions",
        headers={"Authorization": f"Bearer {LLM_KEY}", "Content-Type": "application/json"},
        json={
            "model": LLM_MODEL,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        },
        timeout=90,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def fetch_articles():
    items = []
    for url in FEEDS:
        try:
            d = feedparser.parse(url)
            for e in d.entries[:12]:
                items.append({
                    "title": e.get("title", ""),
                    "link": e.get("link", ""),
                    "summary": e.get("summary", ""),
                    "source": url,
                    "published": e.get("published", ""),
                })
        except Exception as ex:
            log(f"feed fail {url} {ex}")
    return items


def filter_energy(items):
    kw = [
        "seismic", "drilling", "geothermal", "grid", "storage", "energy",
        "oil", "gas", "renewable", "battery", "AI", "machine learning",
        "exploration", "subsurface", "reservoir",
    ]
    out = []
    for it in items:
        text = (it["title"] + " " + it["summary"]).lower()
        if any(k in text for k in kw):
            out.append(it)
    return out


def fact_check(article):
    prompt = f"""Verify this energy/AI news claim against at least two independent sources.
Return JSON only: {{"legit": true/false, "confidence": 0-1, "reason": "short", "key_facts": ["..."]}}
Title: {article['title']}
Summary: {article['summary']}
Link: {article['link']}"""
    try:
        raw = llm(prompt)
        raw = raw.strip().removeprefix("```json").removesuffix("```").strip()
        return json.loads(raw)
    except Exception as ex:
        log(f"factcheck fail {ex}")
        return {"legit": False, "confidence": 0, "reason": str(ex), "key_facts": []}


def make_script(article, facts):
    prompt = f"""Write a 60-second vertical video script in English.
Hook in first 3 seconds. Keep technical terms exact. No fluff.
Return JSON only: {{"script": "...", "title": "...", "hashtags": ["..."]}}
Title: {article['title']}
Facts: {json.dumps(facts)}
Source: {article['link']}"""
    raw = llm(prompt)
    raw = raw.strip().removeprefix("```json").removesuffix("```").strip()
    return json.loads(raw)


def translate_script(script, lang):
    prompt = f"""Translate this 60-second script into {lang}.
Preserve all numbers, units, and technical terms exactly.
Keep the same speaking pace. Return JSON only: {{"script": "..."}}
{script}"""
    raw = llm(prompt)
    raw = raw.strip().removeprefix("```json").removesuffix("```").strip()
    return json.loads(raw)["script"]


def back_translate_check(original, translated, lang):
    prompt = f"""Back-translate this {lang} text to English. Compare with original.
Return JSON only: {{"ok": true/false, "issues": ["..."]}}
Original: {original}
Translated: {translated}"""
    try:
        raw = llm(prompt)
        raw = raw.strip().removeprefix("```json").removesuffix("```").strip()
        return json.loads(raw)
    except Exception:
        return {"ok": True, "issues": []}


def render_video(script_text, lang, tag):
    payload = {
        "type": "avatar",
        "avatar_id": HEYGEN_AVATAR,
        "title": f"ai_energy_{lang}_{tag}",
        "aspect_ratio": "9:16",
        "voice_id": HEYGEN_VOICE,
        "script": script_text,
        "caption": {"file_format": "srt", "style": "default"},
        "output_format": "mp4",
    }
    r = requests.post(
        "https://api.heygen.com/v3/videos",
        headers={"x-api-key": HEYGEN_KEY, "Content-Type": "application/json"},
        json=payload,
        timeout=120,
    )
    r.raise_for_status()
    vid = r.json().get("data", {}).get("video_id") or r.json().get("video_id")
    if not vid:
        raise RuntimeError(f"no video_id {r.text}")
    for _ in range(40):
        time.sleep(15)
        s = requests.get(
            f"https://api.heygen.com/v3/videos/{vid}",
            headers={"x-api-key": HEYGEN_KEY},
            timeout=60,
        ).json()
        st = s.get("data", {}).get("status") or s.get("status")
        if st == "completed":
            url = s.get("data", {}).get("video_url") or s.get("video_url")
            if url:
                return url
        if st == "failed":
            raise RuntimeError(f"heygen failed {s}")
    raise RuntimeError("heygen timeout")


def tg_send(text):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            json={"chat_id": TELEGRAM_CHAT, "text": text, "parse_mode": "HTML"},
            timeout=30,
        )
    except Exception as ex:
        log(f"tg fail {ex}")


def ig_create_container(video_url, caption):
    r = requests.post(
        f"{IG_HOST}/{IG_USER}/media",
        headers={"Authorization": f"Bearer {IG_TOKEN}", "Content-Type": "application/json"},
        json={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
        },
        timeout=60,
    )
    r.raise_for_status()
    return r.json()["id"]


def ig_wait_container(cid):
    for _ in range(30):
        time.sleep(10)
        r = requests.get(
            f"{IG_HOST}/{cid}",
            params={"fields": "status_code", "access_token": IG_TOKEN},
            timeout=30,
        )
        sc = r.json().get("status_code")
        if sc == "FINISHED":
            return True
        if sc in ("ERROR", "EXPIRED"):
            return False
    return False


def ig_publish(cid):
    r = requests.post(
        f"{IG_HOST}/{IG_USER}/media_publish",
        headers={"Authorization": f"Bearer {IG_TOKEN}", "Content-Type": "application/json"},
        json={"creation_id": cid},
        timeout=60,
    )
    r.raise_for_status()
    return r.json()["id"]


def refresh_token():
    global IG_TOKEN
    if not TOKEN_FILE.exists():
        return
    t = TOKEN_FILE.read_text().strip()
    if not t:
        return
    r = requests.get(
        "https://graph.instagram.com/refresh_access_token",
        params={"grant_type": "ig_refresh_token", "access_token": t},
        timeout=30,
    )
    if r.status_code == 200:
        new = r.json()["access_token"]
        TOKEN_FILE.write_text(new)
        TOKEN_FILE.chmod(0o600)
        IG_TOKEN = new
        log("token refreshed")


def run_pipeline():
    log("pipeline start")
    state = load_state()
    seen = set(state.get("seen", []))

    raw = fetch_articles()
    energy = filter_energy(raw)
    log(f"fetched {len(raw)} energy {len(energy)}")

    candidate = None
    for it in energy:
        h = hashlib.sha256(it["link"].encode()).hexdigest()[:16]
        if h in seen:
            continue
        fc = fact_check(it)
        if fc.get("legit") and fc.get("confidence", 0) >= 0.7:
            candidate = (it, fc, h)
            break
        else:
            log(f"skip unverified {it['link']} {fc.get('reason')}")

    if not candidate:
        log("no verified story, skip day")
        tg_send("AI Energy Reels: no verified story today, skipped.")
        return

    article, fc, h = candidate
    script_en = make_script(article, fc.get("key_facts", []))
    log(f"script ok {script_en['title']}")

    variants = {"en": script_en["script"]}
    for lang in LANGS:
        try:
            tr = translate_script(script_en["script"], lang)
            chk = back_translate_check(script_en["script"], tr, lang)
            if chk.get("ok", True):
                variants[lang] = tr
            else:
                log(f"translation rejected {lang} {chk.get('issues')}")
        except Exception as ex:
            log(f"translate fail {lang} {ex}")

    results = {}
    for lang, text in variants.items():
        try:
            vid = render_video(text, lang, h)
            results[lang] = vid
            log(f"rendered {lang} {vid}")
        except Exception as ex:
            log(f"render fail {lang} {ex}")

    if not results:
        tg_send("AI Energy Reels: all renders failed, skipped.")
        return

    caption = f"{script_en['title']}\n\nSource: {article['link']}\n#AI #Energy #Exploration #Seismic #Drilling #Geothermal"
    published = []
    for lang, vid in results.items():
        try:
            cid = ig_create_container(vid, caption)
            ok = ig_wait_container(cid)
            if not ok:
                log(f"container not ready {lang} {cid}")
                continue
            mid = ig_publish(cid)
            published.append((lang, mid))
            log(f"published {lang} {mid}")
            time.sleep(5)
        except Exception as ex:
            log(f"publish fail {lang} {ex}")
            time.sleep(10)

    seen.add(h)
    state["seen"] = list(seen)[-200:]
    state["last_run"] = datetime.utcnow().isoformat()
    state["pending"] = None
    save_state(state)

    if published:
        tg_send(f"AI Energy Reels published: {published}")
    else:
        tg_send("AI Energy Reels: nothing published.")


def daily_job():
    try:
        run_pipeline()
    except Exception as ex:
        log(f"daily job crash {ex}")
        tg_send(f"AI Energy Reels crash: {ex}")


def main():
    refresh_token()
    sched = BlockingScheduler(timezone="Asia/Kolkata")
    sched.add_job(daily_job, "cron", hour=6, minute=0, id="daily")
    sched.add_job(refresh_token, "cron", day=1, hour=3, minute=0, id="token")
    log("scheduler started")
    sched.start()


if __name__ == "__main__":
    main()