"""Loescht ALLE Medien (Posts + Reels) eines Instagram-Business/Creator-Kontos
ueber die "Instagram API with Instagram Login" (graph.instagram.com).

Vorsicht: unwiderruflich. Standardmaessig --dry-run (zeigt nur, was geloescht
wuerde). Echtes Loeschen erst mit --confirm DELETE.

Benoetigte Umgebungsvariablen:
  IG_ACCESS_TOKEN   - Long-Lived Access Token mit instagram_business_content_publish Scope
  IG_ACCOUNT_ID     - Instagram Business Account ID

Nutzung:
  python instagram_delete_all_media.py --expect-username kaufkraft.check
  python instagram_delete_all_media.py --expect-username kaufkraft.check --confirm DELETE
"""
import argparse
import os
import sys
import time

import requests

GRAPH_API_VERSION = "v21.0"
GRAPH_API_BASE = f"https://graph.instagram.com/{GRAPH_API_VERSION}"


def raise_with_details(resp):
    try:
        resp.raise_for_status()
    except requests.HTTPError as exc:
        try:
            detail = resp.json()
        except ValueError:
            detail = resp.text
        raise RuntimeError(f"Graph-API-Fehler ({resp.status_code}): {detail}") from exc


def check_account(access_token, expected):
    resp = requests.get(
        f"{GRAPH_API_BASE}/me", params={"fields": "username", "access_token": access_token}, timeout=30
    )
    raise_with_details(resp)
    actual = resp.json().get("username", "")
    if actual.lower() != expected.lstrip("@").lower():
        raise SystemExit(
            f"Falscher Instagram-Account: Token gehoert zu @{actual}, erwartet @{expected.lstrip('@')}. "
            "Abgebrochen - nichts geloescht."
        )
    print(f"Account-Check ok: @{actual}")
    return actual


def list_all_media(ig_account_id, access_token):
    media = []
    url = f"{GRAPH_API_BASE}/{ig_account_id}/media"
    params = {"fields": "id,media_type,media_product_type,timestamp,permalink", "limit": 50,
              "access_token": access_token}
    while url:
        resp = requests.get(url, params=params, timeout=30)
        raise_with_details(resp)
        data = resp.json()
        media.extend(data.get("data", []))
        url = data.get("paging", {}).get("next")
        params = None  # next-URL enthaelt bereits alle Parameter
    return media


def delete_media(media_id, access_token):
    resp = requests.delete(f"{GRAPH_API_BASE}/{media_id}", params={"access_token": access_token}, timeout=30)
    raise_with_details(resp)
    return resp.json()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm", help='Exakt "DELETE" eingeben, um wirklich zu loeschen.')
    parser.add_argument("--expect-username", required=True,
                         help="Sicherheitscheck: nur loeschen, wenn der Token zu diesem Account gehoert.")
    args = parser.parse_args()

    access_token = os.environ.get("IG_ACCESS_TOKEN")
    ig_account_id = os.environ.get("IG_ACCOUNT_ID")
    if not access_token or not ig_account_id:
        print("IG_ACCESS_TOKEN und IG_ACCOUNT_ID muessen gesetzt sein.")
        sys.exit(1)

    check_account(access_token, args.expect_username)

    media = list_all_media(ig_account_id, access_token)
    print(f"Gefunden: {len(media)} Medien.")
    for m in media:
        print(f"  {m['id']}  {m.get('media_product_type', m.get('media_type')):10s}  "
              f"{m.get('timestamp', '')}  {m.get('permalink', '')}")

    if args.confirm != "DELETE":
        print("\n[dry-run] Nichts geloescht. Mit --confirm DELETE erneut aufrufen, um wirklich zu loeschen.")
        return

    print(f"\nLoesche {len(media)} Medien ...")
    failed = []
    for m in media:
        try:
            delete_media(m["id"], access_token)
            print(f"  geloescht: {m['id']}")
        except RuntimeError as exc:
            print(f"  FEHLER bei {m['id']}: {exc}")
            failed.append(m["id"])
        time.sleep(1)  # Rate Limits schonen

    print(f"\nFertig. {len(media) - len(failed)} geloescht, {len(failed)} fehlgeschlagen.")
    if failed:
        print("Fehlgeschlagen:", ", ".join(failed))
        sys.exit(1)


if __name__ == "__main__":
    main()
