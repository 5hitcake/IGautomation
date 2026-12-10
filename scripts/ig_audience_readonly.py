"""Nur lesen: Follower-Online-Zeiten und Zielgruppe je Instagram-Account.

Postet nichts, schreibt nichts ins Repo. Ergebnis landet als Artefakt audience.json.
Gibt keine Tokens aus.
"""
import json
import os

import requests

GRAPH = "https://graph.instagram.com/v21.0"
ACCOUNTS = [
    ("kaufkraft", "WOE_ACCOUNT_TOKEN"),
    ("mindset", "IG_ACCESS_TOKEN"),
    ("people", "PTNE_API_TOKEN"),
    ("horror", "HORROR_IG_ACCESS_TOKEN"),
    ("mysteries", "MYSTERY_IG_ACCESS_TOKEN"),
    ("jotalabs", "JOTALABS_IG_ACCESS_TOKEN"),
    ("poc", "POWEROFCHRIST_ACCESS_TOKEN"),
]


def get(path, token, **params):
    r = requests.get(f"{GRAPH}/{path}", params=params,
                     headers={"Authorization": f"Bearer {token}"}, timeout=30)
    d = r.json()
    if "error" in d:
        return {"_error": f"{d['error'].get('message', '?')[:200]} (code {d['error'].get('code')})"}
    return d


def main():
    out = {}
    for name, secret in ACCOUNTS:
        token = os.environ.get(secret, "")
        if not token:
            out[name] = {"_error": "kein Token"}
            continue
        acc = {}
        me = get("me", token, fields="user_id,username,followers_count,media_count")
        acc["profile"] = {k: me.get(k) for k in ("username", "followers_count", "media_count", "_error")}
        uid = me.get("user_id") or me.get("id")
        if uid:
            acc["online_followers"] = get(f"{uid}/insights", token, metric="online_followers", period="lifetime")
            for bd in ("country", "city", "age", "gender"):
                acc[f"demographics_{bd}"] = get(f"{uid}/insights", token, metric="follower_demographics",
                                                period="lifetime", metric_type="total_value",
                                                timeframe="this_month", breakdown=bd)
            acc["account_28d"] = get(f"{uid}/insights", token,
                                     metric="reach,views,follows_and_unfollows,profile_links_taps",
                                     period="day", metric_type="total_value")
        out[name] = acc
        print(name, json.dumps(acc["profile"], ensure_ascii=False))
    with open("audience.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
