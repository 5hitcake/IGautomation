"""Nur lesen: prueft, ob Instagram das KI-Label (is_ai_generated) an den neuesten Posts gespeichert hat.

Macht nur GET-Anfragen. Postet nichts, aendert nichts. Gibt Antworten im Log aus (ohne Token).
"""
import os
import requests

TOKEN = os.environ.get("PTNE_API_TOKEN", "")
ACCOUNT = os.environ.get("PTNE_ACCOUNT_TOKEN", "")
VERSIONS = ["v21.0", "v23.0", "v24.0", "v25.0"]
FIELDS = ["is_ai_generated", "ai_generated", "is_ai_info", "ai_info", "ai_label"]


def get(url, params):
    params = {**params, "access_token": TOKEN}
    r = requests.get(url, params=params, timeout=30)
    body = r.text.replace(TOKEN, "***") if TOKEN else r.text
    return r.status_code, body[:20000]


def main():
    if not TOKEN or not ACCOUNT:
        print("Token oder Account-ID fehlt")
        return
    base = "https://graph.instagram.com/v21.0"
    code, body = get(f"{base}/{ACCOUNT}/media", {"fields": "id,timestamp,media_product_type", "limit": 4})
    print("Neueste Medien:", code, body)
    try:
        media = [m["id"] for m in requests.get(
            f"{base}/{ACCOUNT}/media",
            params={"fields": "id", "limit": 4, "access_token": TOKEN}, timeout=30).json()["data"]]
    except Exception as e:  # noqa: BLE001
        print("Konnte Medienliste nicht lesen:", type(e).__name__)
        return
    code, body = get(f"{base}/{ACCOUNT}/media", {"fields": "id,timestamp,is_ai_generated", "limit": 40})
    print("Letzte 12 Posts mit Label-Feld:", code, body)
    for mid in media[:0]:
        print(f"\n=== Medium {mid}")
        for v in VERSIONS:
            b = f"https://graph.instagram.com/{v}"
            for f in FIELDS:
                code, body = get(f"{b}/{mid}", {"fields": f"id,{f}"})
                print(f"{v} field={f}: {code} {body}")


if __name__ == "__main__":
    main()
