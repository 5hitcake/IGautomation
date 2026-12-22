"""Wochen-Auswertung aller Instagram-Accounts + automatischer Posting-Zeit-Test.

1. Sammeln: Fuer jeden Account die Posts der letzten Wochen mit Statistik (Aufrufe, Reichweite,
   Likes, Kommentare, Teilungen, Speicherungen, bei Reels die durchschnittliche Wiedergabedauer).
   Gespeichert in data/insights/<account>.json, damit Entwicklungen ueber Monate sichtbar bleiben.
2. Bericht per Telegram: je Account Aufrufe der Woche, Trend zur Vorwoche, Follower, bester Post,
   und welche Posting-Uhrzeit im Schnitt die meisten Aufrufe bringt.
3. Zeit-Test (content/post_times.json): Fuer Accounts mit mehreren Kandidaten-Uhrzeiten postet der
   Cloudflare-Zeitgeber reihum zu diesen Zeiten. Hat jede Uhrzeit genug ausgewertete Posts, wird
   automatisch die beste festgelegt ("best"); nach RETEST_DAYS beginnt ein neuer Test.

Gezaehlt werden nur Posts, die mindestens MIN_AGE_HOURS alt sind (frische Posts verzerren).
Umgebung: je Account Token-Secret (siehe ACCOUNTS), TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID.
Die Tokens brauchen die Berechtigung instagram_business_manage_insights.

  python ig_insights.py              (sammeln, Zeit-Test auswerten, Bericht senden)
  python ig_insights.py --no-send    (Bericht nur ausgeben)
"""
import argparse
import json
import os
import statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.join(ROOT, "data", "insights")
TIMES_PATH = os.path.join(ROOT, "content", "post_times.json")
GRAPH = "https://graph.instagram.com/v21.0"
BERLIN = ZoneInfo("Europe/Berlin")
LOOKBACK_DAYS = 60
MIN_AGE_HOURS = 48
MIN_POSTS_PER_SLOT = 3
RETEST_DAYS = 56
BASE_METRICS = ["views", "reach", "likes", "comments", "shares", "saved"]
REEL_METRICS = BASE_METRICS + ["ig_reels_avg_watch_time"]

# (Kurzname, Anzeigename, Token-Secret)
ACCOUNTS = [
    ("grillbibel", "Grillbibel", "WOE_ACCOUNT_TOKEN"),
    ("mindset", "@mindset_und.motivation", "IG_ACCESS_TOKEN"),
    ("people", "@people.that.dont.exist", "PTNE_API_TOKEN"),
    ("horror", "@wahre_gruselgeschichten", "HORROR_IG_ACCESS_TOKEN"),
    ("mysteries", "@imysteryhistoryi", "MYSTERY_IG_ACCESS_TOKEN"),
    ("jotalabs", "@stringart.daily (Fadenbilder)", "JOTALABS_IG_ACCESS_TOKEN"),
    ("poc", "@power_of.christ", "POWEROFCHRIST_ACCESS_TOKEN"),
]

# Konten, die umgestellt wurden: aeltere Posts (hier Kaufkraft-Check) nicht mitzaehlen
AB_DATUM = {"grillbibel": datetime(2026, 12, 22, tzinfo=timezone.utc)}


def graph_get(path, token, http=requests, **params):
    url = path if path.startswith("https://") else f"{GRAPH}/{path}"  # Blaettern liefert volle URLs
    resp = http.get(url, params=params, headers={"Authorization": f"Bearer {token}"}, timeout=30)
    data = resp.json()
    if "error" in data:
        raise RuntimeError(f"{data['error'].get('message', '?')} (code {data['error'].get('code')})")
    return data


def parse_insights(data):
    out = {}
    for d in data.get("data", []):
        values = d.get("values") or [{}]
        out[d["name"]] = values[0].get("value", d.get("total_value", {}).get("value"))
    return out


def fetch_insights(token, media, http=requests):
    metrics = REEL_METRICS if media.get("media_product_type") == "REELS" else BASE_METRICS
    try:
        return parse_insights(graph_get(f"{media['id']}/insights", token, http, metric=",".join(metrics)))
    except RuntimeError:
        out = {}
        for m in metrics:  # nicht jede Metrik gibt es fuer jeden Post-Typ
            try:
                out.update(parse_insights(graph_get(f"{media['id']}/insights", token, http, metric=m)))
            except RuntimeError:
                pass
        return out


def collect(token, since, http=requests):
    """Posts seit 'since' mit Statistik. Rueckgabe: (Liste, Followerzahl)."""
    me = graph_get("me", token, http, fields="followers_count,media_count,username")
    posts, path, params = [], "me/media", {
        "fields": "id,caption,timestamp,media_type,media_product_type,permalink", "limit": 50}
    while path:
        data = graph_get(path, token, http, **params)
        stop = False
        for m in data.get("data", []):
            ts = datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
            if ts < since:
                stop = True
                break
            posts.append({
                "id": m["id"], "timestamp": ts.isoformat(), "type": m.get("media_product_type") or m.get(
                    "media_type"), "caption": (m.get("caption") or "").split("\n", 1)[0][:90],
                "permalink": m.get("permalink"), "metrics": fetch_insights(token, m, http),
            })
        nxt = data.get("paging", {}).get("next")
        if stop or not nxt:
            break
        path, params = nxt, {}
    return posts, me.get("followers_count")


def merge_history(path, posts, followers, now):
    hist = {"posts": {}, "followers": []}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            hist = json.load(f)
    for p in posts:
        hist["posts"][p["id"]] = {**hist["posts"].get(p["id"], {}), **p, "fetched_at": now.isoformat()}
    if followers is not None:
        hist["followers"].append({"date": now.date().isoformat(), "count": followers})
        hist["followers"] = hist["followers"][-120:]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(hist, f, ensure_ascii=False, indent=1)
    return hist


def matured(posts, now):
    return [p for p in posts
            if now - datetime.fromisoformat(p["timestamp"]) >= timedelta(hours=MIN_AGE_HOURS)]


def views(p):
    return p.get("metrics", {}).get("views") or 0


def slot_of(p, slots):
    """Ordnet einen Post der naechstgelegenen Kandidaten-Uhrzeit zu (max. 45 Min. Abstand)."""
    local = datetime.fromisoformat(p["timestamp"]).astimezone(BERLIN)
    minutes = local.hour * 60 + local.minute
    best, dist = None, 46
    for s in slots:
        h, m = map(int, s.split(":"))
        d = minutes - (h * 60 + m)
        if 0 <= d < dist:  # gepostet wird kurz NACH dem Start
            best, dist = s, d
    return best


def is_weekend(p):
    return datetime.fromisoformat(p["timestamp"]).astimezone(BERLIN).weekday() >= 5


def evaluate_times(times, hist_by_account, now):
    """Wertet laufende Zeit-Tests aus und legt ggf. die beste Uhrzeit fest. Gibt Textzeilen zurueck."""
    lines = []
    for acc, cfg in times.items():
        if acc.startswith("_"):
            continue
        posts = matured(list(hist_by_account.get(acc, {}).get("posts", {}).values()), now)
        for group in ("weekday", "weekend"):
            g = cfg.get(group)
            if not g:
                continue
            group_posts = [p for p in posts if is_weekend(p) == (group == "weekend")]
            if g.get("best") and g.get("decided"):
                if now - datetime.fromisoformat(g["decided"]) > timedelta(days=RETEST_DAYS):
                    g.pop("best"), g.pop("decided")
                    lines.append(f"🔁 {acc} ({group}): neuer Zeit-Test gestartet")
                continue
            stats = {s: [views(p) for p in group_posts if slot_of(p, g["candidates"]) == s]
                     for s in g["candidates"]}
            if all(len(v) >= MIN_POSTS_PER_SLOT for v in stats.values()):
                best = max(stats, key=lambda s: statistics.median(stats[s]))
                g["best"], g["decided"] = best, now.isoformat()
                lines.append(f"✅ {acc} ({group}): beste Uhrzeit {best} – ab jetzt fest")
            else:
                done = ", ".join(f"{s}: {len(v)}" for s, v in stats.items())
                lines.append(f"🧪 {acc} ({group}): Zeit-Test läuft ({done} von je {MIN_POSTS_PER_SLOT})")
    return lines


def hour_table(posts):
    by_hour = defaultdict(list)
    for p in posts:
        by_hour[datetime.fromisoformat(p["timestamp"]).astimezone(BERLIN).hour].append(views(p))
    return {h: statistics.mean(v) for h, v in sorted(by_hour.items())}


def account_report(label, hist, now):
    posts = list(hist["posts"].values())
    week = [p for p in posts if now - datetime.fromisoformat(p["timestamp"]) <= timedelta(days=7)]
    prev = [p for p in posts
            if timedelta(days=7) < now - datetime.fromisoformat(p["timestamp"]) <= timedelta(days=14)]
    v_week, v_prev = sum(map(views, week)), sum(map(views, prev))
    trend = "" if not v_prev else f" ({'↑' if v_week >= v_prev else '↓'} {v_week - v_prev:+d})"
    fol = hist.get("followers") or []
    fol_txt = ""
    if fol:
        fol_txt = f", {fol[-1]['count']} Follower"
        old = [f for f in fol if f["date"] <= (now - timedelta(days=7)).date().isoformat()]
        if old:
            fol_txt += f" ({fol[-1]['count'] - old[-1]['count']:+d})"
    lines = [f"\n📊 {label}: {len(week)} Posts, {v_week} Aufrufe{trend}{fol_txt}"]
    if week:
        best = max(week, key=views)
        m = best.get("metrics", {})
        lines.append(f"  🏆 {views(best)} Aufrufe · {m.get('likes', 0)} ♥ · {m.get('comments', 0)} 💬 · "
                     f"{m.get('shares', 0)} ↗ – {best.get('caption', '')[:50]}")
        watch = [p["metrics"]["ig_reels_avg_watch_time"] / 1000 for p in week
                 if p.get("metrics", {}).get("ig_reels_avg_watch_time")]
        if watch:
            lines.append(f"  ⏱ Ø Wiedergabe {statistics.mean(watch):.1f} s pro Reel")
    hours = hour_table(matured(posts, now))
    if len(hours) >= 2:
        top = sorted(hours.items(), key=lambda kv: kv[1], reverse=True)[:3]
        lines.append("  🕐 Beste Uhrzeiten: " + ", ".join(f"{h}–{h + 1} Uhr Ø {v:.0f}" for h, v in top))
    return lines


def send_telegram(text):
    bot, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not bot or not chat:
        return
    for i in range(0, len(text), 3900):
        requests.post(f"https://api.telegram.org/bot{bot}/sendMessage",
                      json={"chat_id": chat, "text": text[i:i + 3900]}, timeout=30)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-send", action="store_true")
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=LOOKBACK_DAYS)
    out, hists = ["📈 Instagram-Wochenbericht"], {}
    for slug, label, secret in ACCOUNTS:
        token = os.environ.get(secret, "").strip()
        if not token:
            print(f"{label}: kein Token ({secret}) - uebersprungen")
            continue
        try:
            posts, followers = collect(token, max(since, AB_DATUM.get(slug, since)))
        except RuntimeError as exc:
            out.append(f"\n⚠️ {label}: keine Daten ({str(exc)[:100]})")
            continue
        hists[slug] = merge_history(os.path.join(DATA_DIR, f"{slug}.json"), posts, followers, now)
        out += account_report(label, hists[slug], now)
    if os.path.exists(TIMES_PATH):
        with open(TIMES_PATH, encoding="utf-8") as f:
            times = json.load(f)
        lines = evaluate_times(times, hists, now)
        if lines:
            out += ["\n⏰ Posting-Zeiten"] + lines
        with open(TIMES_PATH, "w", encoding="utf-8") as f:
            json.dump(times, f, ensure_ascii=False, indent=2)
            f.write("\n")
    text = "\n".join(out)
    print(text)
    if not args.no_send:
        send_telegram(text)


if __name__ == "__main__":
    main()
