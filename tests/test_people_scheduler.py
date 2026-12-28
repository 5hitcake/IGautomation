"""Der Cloudflare-Zeitgeber muss zu den Modi von people_post.yml passen."""
import os
import re

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
WORKER = os.path.join(ROOT, "cloudflare", "people_scheduler")


def _worker_schedule():
    with open(os.path.join(WORKER, "src", "index.js"), encoding="utf-8") as f:
        js = f.read()
    block = js.split("export const SCHEDULE = {", 1)[1].split("};", 1)[0]
    return dict(re.findall(r'"([^"]+)":\s*"([^"]+)"', block))


def _worker_js():
    with open(os.path.join(WORKER, "src", "index.js"), encoding="utf-8") as f:
        return f.read()


def _story_cron():
    return re.search(r'STORY_CRON = "([^"]+)"', _worker_js()).group(1)


def _story_slots():
    block = _worker_js().split("export const STORY_SLOTS = {", 1)[1].split("};", 1)[0]
    return re.findall(r'"(\d\d):(\d\d)": \{ slot: "([^"]+)", account: "(\w+)" \}', block)


def test_story_slots_match_cron_and_workflow():
    minutes, hours = _story_cron().split()[:2]
    with open(os.path.join(ROOT, ".github", "workflows", "story_reels.yml"), encoding="utf-8") as f:
        wf = f.read()
    slots = _story_slots()
    assert len(slots) == 4
    for hh, mm, slot, account in slots:
        assert hh in hours.split(",") and mm in minutes.split(",")
        assert slot == f"{int(mm)} {int(hh)} * * *"
        assert f'"{slot}") acc={account};' in wf


def test_crons_match_schedule():
    with open(os.path.join(WORKER, "wrangler.toml"), encoding="utf-8") as f:
        toml = f.read()
    crons = re.findall(r'^\s*"([0-9*/ ,-]+)",', toml, re.M)
    assert sorted(crons) == sorted([*_worker_schedule(), _story_cron()])
    assert len(crons) <= 5  # Gratis-Tarif: max. 5 Cron-Trigger pro Konto


def test_modes_exist_in_workflow():
    with open(os.path.join(ROOT, ".github", "workflows", "people_post.yml"), encoding="utf-8") as f:
        wf = f.read()
    options = re.findall(r'^\s+- "([^"]+)"$', wf.split("options:", 1)[1].split("wait_minutes:", 1)[0], re.M)
    assert "Einzelner Post" in options
    for mode in _worker_schedule().values():
        assert mode in options
        # Der Modus muss im Schritt "Posting-Termin bestimmen" auch einen Fall haben.
        cases = re.findall(r'^\s+("?[^)\n]+"?\*?)\)', wf, re.M)
        assert any(mode.startswith(c.rstrip("*").strip('"')) for c in cases)


def test_grillbibel_slots_reachable_by_cron_in_summer_and_winter():
    """Reel 13:52, Wischbeitrag 17:52 deutscher Zeit."""
    minutes, hours = _story_cron().split()[:2]
    js = _worker_js()
    assert 'weekday: "13:52"' in js and 'weekend: "13:52"' in js
    assert 'GRILLBIBEL_BEITRAG_SLOT = "17:52"' in js
    assert "52" in minutes.split(",")
    for h in ("11", "12", "15", "16"):
        assert h in hours.split(",")


def test_grillbibel_workflow_accepts_worker_inputs():
    with open(os.path.join(ROOT, ".github", "workflows", "grillbibel_post.yml"), encoding="utf-8") as f:
        wf = f.read()
    assert 'GRILLBIBEL_WORKFLOW = "grillbibel_post.yml"' in _worker_js()
    for name in ("art:", "rezept:", "publish:", "planned:"):
        assert name in wf.split("workflow_dispatch:", 1)[1].split("permissions:", 1)[0]


def test_token_refresh_slot_reachable_by_cron_in_summer_and_winter():
    """Mo 10:22 deutscher Zeit = 09:22 UTC (Winter) bzw. 08:22 UTC (Sommer)."""
    minutes, hours = _story_cron().split()[:2]
    js = _worker_js()
    assert 'TOKEN_SLOT = { weekday: "Mon", hhmm: "10:22" }' in js
    assert 'TOKEN_WORKFLOW = "token_refresh.yml"' in js
    assert "22" in minutes.split(",")
    assert {"8", "9"} <= set(hours.split(","))
    with open(os.path.join(ROOT, ".github", "workflows", "token_refresh.yml"), encoding="utf-8") as f:
        wf = f.read()
    assert "dry_run:" in wf and "schedule:" not in wf


def test_poc_slots_reachable_by_cron_in_summer_and_winter():
    """Power of Christ: 06:52 / 16:22 deutscher Zeit muessen in Sommer- (UTC+2) und Winterzeit (UTC+1)
    vom gemeinsamen Cron getroffen werden und in poc_post.yml einen Fall haben."""
    minutes, hours = _story_cron().split()[:2]
    js = _worker_js()
    assert 'POC_WORKFLOW = "poc_post.yml"' in js
    block = js.split("export const POC_SLOTS = {", 1)[1].split("};", 1)[0]
    slots = re.findall(r'"(\d\d):(\d\d)": "(poc-\w+)"', block)
    assert {s for *_, s in slots} == {"poc-prep", "poc-verse", "poc-story"}
    with open(os.path.join(ROOT, ".github", "workflows", "poc_post.yml"), encoding="utf-8") as f:
        wf = f.read()
    for hh, mm, slot in slots:
        assert mm in minutes.split(",")
        for offset in (1, 2):
            assert str(int(hh) - offset) in hours.split(","), (hh, offset)
        assert f"{slot})" in wf
    # Die Story-Reel-Slots (UTC) duerfen von den neuen Stunden nicht getroffen werden
    for hh, mm, *_ in _story_slots():
        assert f"{hh}:{mm}" not in {f"{h}:{m}" for h, m, _ in slots}


def test_post_time_test_slots_reachable_by_cron():
    """Kandidaten-Uhrzeiten aus content/post_times.json muessen im STORY_CRON liegen (Winter + Sommer)."""
    import json

    minutes, hours = _story_cron().split()[:2]
    with open(os.path.join(ROOT, "content", "post_times.json"), encoding="utf-8") as f:
        times = json.load(f)
    for acc, cfg in times.items():
        if acc.startswith("_"):
            continue
        for group in cfg.values():
            for slot in group["candidates"]:
                h, m = slot.split(":")
                assert m in minutes.split(",")
                for offset in (1, 2):  # MEZ / MESZ
                    assert str(int(h) - offset) in hours.split(","), (acc, slot, offset)


def test_mindset_slot_reachable_by_cron_and_workflow_has_no_github_cron():
    """Mindset 20:52 deutscher Zeit = 19:52 UTC (Winter) bzw. 18:52 UTC (Sommer)."""
    minutes, hours = _story_cron().split()[:2]
    js = _worker_js()
    hh, mm = re.search(r'MINDSET_SLOT = "(\d\d):(\d\d)"', js).groups()
    assert 'MINDSET_WORKFLOW = "daily_post.yml"' in js
    assert mm in minutes.split(",")
    for offset in (1, 2):
        assert str(int(hh) - offset) in hours.split(",")
    with open(os.path.join(ROOT, ".github", "workflows", "daily_post.yml"), encoding="utf-8") as f:
        wf = f.read()
    assert "schedule:" not in wf and "slot:" in wf


def test_comment_replies_every_two_hours():
    """Minute 22 jeder geraden UTC-Stunde muss im STORY_CRON liegen."""
    minutes, hours = _story_cron().split()[:2]
    assert "22" in minutes.split(",")
    assert {str(h) for h in range(0, 24, 2)} <= set(hours.split(","))
    assert 'COMMENTS_WORKFLOW = "ig_comment_replies.yml"' in _worker_js()


def test_arcade_daily_slot_reachable_by_cron_and_workflow_inputs():
    """Arcade-Top-10 00:22 deutscher Zeit = 23:22 UTC (Winter) bzw. 22:22 UTC (Sommer)."""
    minutes, hours = _story_cron().split()[:2]
    js = _worker_js()
    hh, mm = re.search(r'ARCADE_DAILY_SLOT = "(\d\d):(\d\d)"', js).groups()
    assert mm in minutes.split(",")
    for offset in (1, 2):
        assert str((int(hh) - offset) % 24) in hours.split(",")
    with open(os.path.join(ROOT, ".github", "workflows", "arcade_daily.yml"), encoding="utf-8") as f:
        wf = f.read()
    mode = re.search(r'mode: "([^"]+)", day: ""', js).group(1)
    assert f"- \"{mode}\"" in wf and "day:" in wf


def test_arcade_stats_slot_reachable_by_cron():
    """Tageszahlen 23:52 deutscher Zeit = 22:52 UTC (Winter) bzw. 21:52 UTC (Sommer)."""
    minutes, hours = _story_cron().split()[:2]
    hh, mm = re.search(r'ARCADE_STATS_SLOT = "(\d\d):(\d\d)"', _worker_js()).groups()
    assert mm in minutes.split(",")
    for offset in (1, 2):
        assert str((int(hh) - offset) % 24) in hours.split(",")
    assert os.path.exists(os.path.join(ROOT, ".github", "workflows", "arcade_stats.yml"))
