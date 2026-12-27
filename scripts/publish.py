"""Veroeffentlicht den zuletzt generierten Post (assets/generated/next_post.json)
ueber die "Instagram API with Instagram Login" (graph.instagram.com) - funktioniert
mit einem Instagram Business/Creator-Konto ohne Verknuepfung zu einer Facebook-Seite.

Benoetigte Umgebungsvariablen:
  IG_ACCESS_TOKEN   - Long-Lived Access Token mit instagram_business_content_publish Scope
  IG_ACCOUNT_ID     - Instagram Business Account ID (aus GET /me?fields=user_id)
  GITHUB_REPOSITORY - wird von GitHub Actions automatisch gesetzt (owner/repo),
                       dient zur Bildung der oeffentlichen raw.githubusercontent.com URL

Nutzung:
  python publish.py            (echter Publish-Call)
  python publish.py --dry-run  (zeigt nur die Payloads, ruft die API nicht auf)
"""
import argparse
import json
import os
import sys
import time

import requests
from common import GENERATED_DIR
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

GRAPH_API_VERSION = "v21.0"
# graph.instagram.com = "Instagram API with Instagram Login": funktioniert direkt mit einem
# Instagram Business/Creator-Konto, OHNE Verknuepfung zu einer Facebook-Seite.
GRAPH_API_BASE = f"https://graph.instagram.com/{GRAPH_API_VERSION}"
POLL_INTERVAL_SECONDS = 10
MAX_POLL_ATTEMPTS = 30


def make_session():
    """requests-Session mit automatischem Retry (Exponential Backoff) fuer
    voruebergehende Netzwerk-/Server-Fehler (Timeouts, 429, 5xx). Echte
    Client-Fehler (4xx wie ungueltiger Token) werden NICHT wiederholt, da sie
    sich durch erneutes Versuchen nicht loesen."""
    session = requests.Session()
    retry = Retry(
        total=4,
        backoff_factor=2,  # 2s, 4s, 8s, 16s
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    return session


def raise_with_details(resp):
    try:
        resp.raise_for_status()
    except requests.HTTPError as exc:
        try:
            detail = resp.json()
        except ValueError:
            detail = resp.text
        raise RuntimeError(f"Graph-API-Fehler ({resp.status_code}): {detail}") from exc


SESSION = make_session()


def public_asset_url(relative_path, dry_run=False, branch="main"):
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        if dry_run:
            repo = "<owner>/<repo>"
        else:
            raise RuntimeError(
                "GITHUB_REPOSITORY ist nicht gesetzt. Lokal: setze es manuell auf 'owner/repo'."
            )
    return f"https://raw.githubusercontent.com/{repo}/{branch}/{relative_path}"


def wait_for_media_ready(creation_id, access_token, dry_run):
    """Pollt den Media-Container, bis Instagram ihn fertig verarbeitet hat
    (status_code=FINISHED). Noetig sowohl fuer Reels als auch fuer Bilder -
    media_publish schlaegt sonst mit "Media ID is not available" fehl, wenn
    zu frueh aufgerufen wird."""
    if dry_run:
        print(f"[dry-run] wuerde auf status_code=FINISHED fuer {creation_id} pollen")
        return
    for attempt in range(MAX_POLL_ATTEMPTS):
        resp = SESSION.get(
            f"{GRAPH_API_BASE}/{creation_id}",
            params={"fields": "status_code,status", "access_token": access_token},
            timeout=30,
        )
        raise_with_details(resp)
        status = resp.json().get("status_code")
        print(f"Status ({attempt + 1}/{MAX_POLL_ATTEMPTS}): {status}")
        if status == "FINISHED":
            return
        if status == "ERROR":
            raise RuntimeError(f"Media-Verarbeitung fehlgeschlagen: {resp.json()}")
        time.sleep(POLL_INTERVAL_SECONDS)
    raise TimeoutError("Media wurde nicht rechtzeitig verarbeitet (status_code != FINISHED)")


def create_carousel_children(ig_account_id, access_token, post, dry_run):
    """Ein Container je Seite (Bild oder Video). Videos muessen fertig verarbeitet sein,
    bevor der Karussell-Container sie verwenden darf."""
    children = []
    for rel in post["files"]:
        url = public_asset_url(rel, dry_run=dry_run, branch=post.get("branch", "main"))
        params = {"access_token": access_token, "is_carousel_item": "true"}
        if rel.lower().endswith((".mp4", ".mov")):
            params.update(media_type="VIDEO", video_url=url)
        else:
            params["image_url"] = url
        if dry_run:
            print("[dry-run] POST /media (Seite) mit:", json.dumps({**params, "access_token": "***"}))
            children.append(f"dry-run-{len(children) + 1}")
            continue
        resp = SESSION.post(f"{GRAPH_API_BASE}/{ig_account_id}/media", data=params, timeout=60)
        raise_with_details(resp)
        children.append(resp.json()["id"])
    for child in children:
        wait_for_media_ready(child, access_token, dry_run)
    return children


def create_media_container(ig_account_id, access_token, post, dry_run):
    params = {"access_token": access_token}
    if post["type"] == "carousel":
        params["media_type"] = "CAROUSEL"
        params["children"] = ",".join(create_carousel_children(ig_account_id, access_token, post, dry_run))
        asset_url = None
    else:
        asset_url = public_asset_url(post["file"], dry_run=dry_run, branch=post.get("branch", "main"))
    if post["type"] == "reel":
        params["media_type"] = "REELS"
        params["video_url"] = asset_url
        if post.get("cover"):   # eigenes Titelbild (liegt neben dem Video)
            params["cover_url"] = public_asset_url(post["cover"], dry_run=dry_run,
                                                   branch=post.get("branch", "main"))
        elif post.get("thumb_offset") is not None:
            params["thumb_offset"] = str(post["thumb_offset"])
    elif post["type"] == "story":
        # Stories haben keine Caption. Unterstuetzt sowohl Bild- als auch
        # Video-Stories (z.B. ein Reel, das zusaetzlich als Story geteilt wird).
        params["media_type"] = "STORIES"
        if post["file"].lower().endswith((".mp4", ".mov")):
            params["video_url"] = asset_url
        else:
            params["image_url"] = asset_url
    elif post["type"] != "carousel":
        params["image_url"] = asset_url
    if post["type"] != "story":
        params["caption"] = post["caption"]
    # Instagram-Label "KI-Info" (is_ai_generated). Pflicht fuer realistische KI-Bilder,
    # sonst wird das Profil Nicht-Followern nicht mehr empfohlen.
    ai_label = post.get("ai_generated", os.environ.get("IG_AI_LABEL", "").lower() == "true")
    if ai_label:
        params["is_ai_generated"] = "true"

    if dry_run:
        print("[dry-run] POST /media mit:")
        print(json.dumps({**params, "access_token": "***"}, ensure_ascii=False, indent=2))
        return "dry-run-creation-id"

    resp = SESSION.post(f"{GRAPH_API_BASE}/{ig_account_id}/media", data=params, timeout=60)
    if not resp.ok and "is_ai_generated" in params and "is_ai_generated" in resp.text:
        # Falls die API das Feld (noch) ablehnt: lieber ohne Label posten als gar nicht.
        print(f"::warning::KI-Label abgelehnt ({resp.text[:200]}) - poste ohne Label.")
        params.pop("is_ai_generated")
        resp = SESSION.post(f"{GRAPH_API_BASE}/{ig_account_id}/media", data=params, timeout=60)
    raise_with_details(resp)
    creation_id = resp.json()["id"]
    print(f"Media-Container erstellt: {creation_id}")
    return creation_id


PUBLISH_RETRY_WAIT = 20  # Sekunden


def is_retryable_publish_error(resp):
    """Meta meldet gelegentlich 'Media Not Found' (Subcode 2207006) fuer einen Container, der
    gerade noch FINISHED war, oder einen voruebergehenden Fehler. Dann lohnt ein neuer Versuch."""
    try:
        err = resp.json().get("error", {})
    except ValueError:
        return False
    return err.get("error_subcode") == 2207006 or bool(err.get("is_transient"))


def publish_media(ig_account_id, access_token, creation_id, dry_run, attempts=3, wait=None):
    if dry_run:
        print(f"[dry-run] POST /media_publish mit creation_id={creation_id}")
        return
    wait = PUBLISH_RETRY_WAIT if wait is None else wait
    for attempt in range(1, attempts + 1):
        resp = SESSION.post(
            f"{GRAPH_API_BASE}/{ig_account_id}/media_publish",
            data={"creation_id": creation_id, "access_token": access_token},
            timeout=60,
        )
        if resp.ok or attempt == attempts or not is_retryable_publish_error(resp):
            break
        print(f"Veroeffentlichen fehlgeschlagen (Versuch {attempt}/{attempts}), neuer Versuch in {wait} s")
        time.sleep(wait)
    raise_with_details(resp)
    print(f"Veroeffentlicht: {resp.json()}")


def create_and_publish(ig_account_id, access_token, post, dry_run):
    """Container anlegen, warten, veroeffentlichen. Schlaegt die Verarbeitung bei Meta fehl
    (Container 'verschwunden', status_code=ERROR oder Timeout beim Warten - kommt bei Meta
    gelegentlich voruebergehend vor, auch ohne erkennbaren Grund am Video/Bild selbst), wird
    EINMAL ein frischer Container angelegt, bevor endgueltig aufgegeben wird."""
    for round_ in (1, 2):
        creation_id = create_media_container(ig_account_id, access_token, post, dry_run)
        try:
            wait_for_media_ready(creation_id, access_token, dry_run)
            publish_media(ig_account_id, access_token, creation_id, dry_run)
            return
        except (RuntimeError, TimeoutError) as exc:
            if round_ == 2:
                raise
            print(f"Verarbeitung/Veroeffentlichung fehlgeschlagen ({exc}) - lege einen neuen Container an.")
            time.sleep(PUBLISH_RETRY_WAIT)


def current_username(access_token):
    resp = SESSION.get(
        f"{GRAPH_API_BASE}/me", params={"fields": "username", "access_token": access_token}, timeout=30
    )
    raise_with_details(resp)
    return resp.json().get("username", "")


def check_account(access_token, expected):
    """Bricht ab, wenn der Token zu einem anderen Instagram-Account gehoert als erwartet."""
    actual = current_username(access_token)
    if actual.lower() != expected.lstrip("@").lower():
        raise SystemExit(
            f"Falscher Instagram-Account: Token gehoert zu @{actual}, erwartet @{expected.lstrip('@')}. "
            "Es wurde NICHT gepostet - Secrets pruefen."
        )
    print(f"Account-Check ok: @{actual}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--post-file",
        default=os.path.join(GENERATED_DIR, "next_post.json"),
        help=(
            "Pfad zur next_post.json (Standard: assets/generated/next_post.json). "
            "Damit laesst sich derselbe Publish-Code auch fuer einen zweiten "
            "Instagram-Account mit anderem Content verwenden, z.B. "
            "assets/tiktok_generated/next_post.json."
        ),
    )
    parser.add_argument(
        "--expect-username",
        help="Sicherheitscheck: nur posten, wenn der Token zu diesem Instagram-Account gehoert (ohne @).",
    )
    args = parser.parse_args()

    next_post_path = args.post_file
    if not os.path.exists(next_post_path):
        print(
            f"Kein next_post.json unter {next_post_path} gefunden - zuerst den "
            "passenden Generierungs-Schritt ausfuehren."
        )
        sys.exit(1)

    with open(next_post_path, "r", encoding="utf-8") as f:
        post = json.load(f)

    access_token = os.environ.get("IG_ACCESS_TOKEN", "" if args.dry_run else None)
    ig_account_id = os.environ.get("IG_ACCOUNT_ID", "" if args.dry_run else None)
    if not args.dry_run and (not access_token or not ig_account_id):
        print("IG_ACCESS_TOKEN und IG_ACCOUNT_ID muessen gesetzt sein (siehe README Setup).")
        sys.exit(1)

    if args.expect_username and not args.dry_run:
        check_account(access_token, args.expect_username)

    create_and_publish(ig_account_id, access_token, post, args.dry_run)


if __name__ == "__main__":
    main()
