"""Bilder fuer die Party-Reels ueber Pollinations erzeugen (mit Referenzbild).

Liest Auftraege aus einer JSON-Datei: [{"name", "prompt", "model", "ref", "width", "height"}].
"ref" ist ein Pfad im Repo; er wird als oeffentliche raw.githubusercontent-URL des
angegebenen Branches mitgeschickt. Ergebnisse landen in assets/party/gen/<name>.png.

Umgebung: POLLI_TOKEN, GITHUB_REPOSITORY, REF_BRANCH.
"""
import json
import os
import sys
import time

import requests

API = "https://gen.pollinations.ai/image/"


def main(jobs_path):
    token = os.environ["POLLI_TOKEN"].strip()
    repo, branch = os.environ["GITHUB_REPOSITORY"], os.environ["REF_BRANCH"]
    out_dir = os.path.join("assets", "party", "gen")
    os.makedirs(out_dir, exist_ok=True)
    failed = 0
    for job in json.load(open(jobs_path, encoding="utf-8")):
        params = {"model": job.get("model", "google/gemini-nano-banana-2.1"),
                  "width": job.get("width", 1024), "height": job.get("height", 1024),
                  "seed": job.get("seed", 7), "nologo": "true"}
        if job.get("ref"):
            params["image"] = f"https://raw.githubusercontent.com/{repo}/{branch}/{job['ref']}"
        url = API + requests.utils.quote(job["prompt"], safe="")
        for attempt in range(3):
            resp = requests.get(url, params=params, headers={"Authorization": f"Bearer {token}"}, timeout=300)
            if resp.ok and resp.headers.get("Content-Type", "").startswith("image/"):
                ext = "jpg" if "jpeg" in resp.headers["Content-Type"] else "png"
                path = os.path.join(out_dir, f"{job['name']}.{ext}")
                open(path, "wb").write(resp.content)
                print(f"OK {job['name']} ({params['model']}) -> {path}")
                break
            print(f"Versuch {attempt + 1} {job['name']}: HTTP {resp.status_code} {resp.text[:300]}")
            time.sleep(20)
        else:
            failed += 1
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main(sys.argv[1])
