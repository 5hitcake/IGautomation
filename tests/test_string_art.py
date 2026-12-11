"""Fadenbild-Reels: Motivwahl, Texte, Zeitgeber-Termine und Workflow passen zusammen."""
import json
import os
import random
import re
from datetime import datetime, timedelta, timezone

import string_post as sp

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))


def _cfg():
    with open(sp.CONFIG, encoding="utf-8") as f:
        return json.load(f)


def test_motifs_have_unique_ids_and_known_kinds():
    cfg = _cfg()
    ids = [m["id"] for m in cfg["motifs"]]
    assert len(ids) == len(set(ids))
    for m in cfg["motifs"]:
        assert m["kind"] in cfg["weights"], m
        assert m.get("subject") or m.get("figure"), m


def test_pick_motif_avoids_recent_posts():
    cfg = _cfg()
    now = datetime.now(timezone.utc).isoformat()
    supers = [m["id"] for m in cfg["motifs"] if m["kind"] == "superhero"]
    done = set(supers[:-1]) | set(cfg.get("start_queue", []))
    log = {"posts": [{"id": i, "date": now} for i in done], "skipped": []}
    m = sp.pick_motif(cfg, log, random.Random(1), kind="superhero")
    assert m["id"] == supers[-1]


def test_posted_motifs_never_repeat_but_old_rejections_may():
    old = (datetime.now(timezone.utc) - timedelta(days=sp.NO_REPEAT_DAYS + 400)).isoformat()
    log = {"posts": [{"id": "batman", "date": old}], "skipped": [{"id": "joker", "date": old}]}
    assert sp.recent_ids(log) == {"batman"}  # einmal gepostet = nie wieder


def test_prompts_ask_for_contrast_and_white_background():
    for m in _cfg()["motifs"]:
        if m["kind"] == "illusion":
            continue
        p = sp.prompt_for(m)
        assert "black and white" in p and "white" in p.split("black and white", 1)[1]


def test_caption_has_hook_counts_and_hashtags():
    m = {"id": "batman", "kind": "superhero", "title": "Batman", "tags": ["batman", "dc"]}
    spec = {"nails": [0] * 360, "segs": [0] * 5000}
    cap = sp.caption_for(m, spec)
    assert "360 nails" in cap and "5000" in cap
    assert "#stringart" in cap and "#batman" in cap
    assert len(cap) < 2200


def test_worker_string_slots_match_workflow_and_cron():
    with open(os.path.join(ROOT, "cloudflare", "people_scheduler", "src", "index.js"), encoding="utf-8") as f:
        js = f.read()
    cron = re.search(r'STORY_CRON = "([^"]+)"', js).group(1)
    minutes, hours = cron.split()[0].split(","), cron.split()[1].split(",")
    block = js.split("export const STRING_SLOTS = {", 1)[1].split("};", 1)[0]
    slots = dict(re.findall(r'"(\d\d:\d\d)":\s*"([^"]+)"', block))
    assert len(slots) == 2
    with open(os.path.join(ROOT, ".github", "workflows", "string_art.yml"), encoding="utf-8") as f:
        wf = f.read()
    for hhmm, slot in slots.items():
        h, mnt = hhmm.split(":")
        assert str(int(h)) in hours and mnt in minutes, hhmm
        assert f'"{slot}")' in wf, slot  # Workflow kennt den Termin


def test_start_queue_comes_first_then_mix():
    cfg = _cfg()
    q = cfg["start_queue"]
    assert sp.pick_motif(cfg, {"posts": []}, random.Random(1))["id"] == q[0]
    now = datetime.now(timezone.utc).isoformat()
    done = {"posts": [{"id": i, "date": now} for i in q]}
    assert sp.pick_motif(cfg, done, random.Random(1), kind="animal")["id"] not in q


def test_square_nail_jitter_breaks_regular_grid_but_stays_on_sides():
    import numpy as np
    import string_art as sa
    even, side = sa.frame_nails("square", 360)
    jit, side2 = sa.frame_nails("square", 360, jitter=0.35)
    assert (side == side2).all()
    step = sa.WORK * 0.98 / 90
    diff = np.abs(even - jit)
    assert 0 < diff.max() <= 0.35 * step + 1e-6        # nur leicht verschoben
    assert (np.minimum(diff[:, 0], diff[:, 1]) == 0).all()  # nur entlang der Seite
    assert (jit == sa.frame_nails("square", 360, jitter=0.35)[0]).all()  # immer gleich
    c1, _ = sa.frame_nails("circle", 360)
    c2, _ = sa.frame_nails("circle", 360, jitter=0.35)
    assert (c1 == c2).all()


def test_trend_names_reach_the_image_prompt(monkeypatch):
    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {"items": [{"articles": [{"article": "Dwayne_Johnson"}, {"article": "Shrek"}]}]}
    monkeypatch.setattr(sp.requests, "get", lambda *a, **k: R())
    answer = json.dumps({"picks": [
        {"title": "Dwayne Johnson", "kind": "person", "subject_en": "bald muscular man",
         "title_en": "Dwayne Johnson"},
        {"title": "Shrek", "kind": "character", "subject_en": "green ogre with trumpet ears",
         "title_en": "Shrek"},
        {"title": "Snow leopard", "kind": "animal", "subject_en": "a snow leopard",
         "title_en": "Snow Leopard"}]})
    monkeypatch.setattr(sp, "cf_chat", lambda prompt: answer)
    rock, shrek, leo = sp.trending_motifs(set())
    assert rock["kind"] == "trending" and "Dwayne Johnson" in sp.prompt_for(rock)  # Name, nicht nur Aussehen
    assert shrek["kind"] == "superhero" and sp.prompt_for(shrek).count("Shrek") == 1
    assert leo["subject"] == "a snow leopard"


def test_prompts_demand_3d_depth_not_cartoons():
    for kind in ("superhero", "game", "animal", "icon", "trending"):
        p = sp.prompt_for({"kind": kind, "subject": "X"})
        assert "three-dimensional depth" in p and "not a cartoon" in p, kind
    assert "live-action" in sp.TREND_PROMPT and "flat 2D cartoons" in sp.TREND_PROMPT
    assert "actors" in sp.TREND_PROMPT  # echte Personen bleiben erlaubt


def test_quality_bar_is_seven():
    import string_quality as sq
    assert sq.MIN_SCORE == 7 and sp.TEMPLATE_TRIES == 3


def test_new_patterns_build_and_stay_sparse():
    cfg = _cfg()
    figs = [m for m in cfg["motifs"] if m["kind"] == "illusion"]
    want = {"mandala", "wave", "donut", "square_wormhole", "twin", "hypno", "iris",
            "tri_twist", "tri_tunnel", "tri_hexagon"}
    assert want <= {m["figure"] for m in figs}
    assert "flower" not in {m["figure"] for m in figs}  # gefiel nicht (11.12.)
    for m in figs:
        spec, shape = sp.build_spec(m, None, random.Random(3))
        n = len(spec["nails"])
        assert shape == ("square" if m["figure"] == "square_wormhole" else "circle"), m["id"]
        assert 300 < len(spec["segs"]) < 2500, m["id"]  # nicht zugewebt
        assert all(0 <= a < n and 0 <= b < n and a != b and 0 <= c < len(spec["colors"])
                   for a, b, c in spec["segs"])


def test_patterns_only_two_to_three_times_a_week():
    now = datetime(2026, 12, 12, 10, tzinfo=timezone.utc)
    ids = {"wormhole", "iris"}

    def log(*days_ago):
        return {"posts": [{"id": "iris", "date": (now - timedelta(days=d)).isoformat()} for d in days_ago]}
    assert sp.pattern_allowed(log(), ids, now)
    assert not sp.pattern_allowed(log(1), ids, now)             # Mindestabstand 2 Tage
    assert sp.pattern_allowed(log(3), ids, now)
    assert not sp.pattern_allowed(log(3, 4.5, 6), ids, now)     # schon 3 in dieser Woche
    assert sp.pattern_allowed(log(3, 8, 9), ids, now)
    cfg = _cfg()
    w = cfg["weights"]
    per_week = 14 * w["illusion"] / sum(w.values())
    assert 2 <= per_week <= 3  # 2 Reels pro Tag -> im Schnitt 2-3 Muster pro Woche


def test_no_pattern_picked_when_week_is_full(monkeypatch):
    monkeypatch.setattr(sp, "trending_motifs", lambda avoid: [])  # kein Netz im Test
    cfg = _cfg()
    now = datetime.now(timezone.utc)
    posted = [{"id": i, "date": now.isoformat()} for i in cfg.get("start_queue", [])]
    posted.append({"id": "iris", "kind": "illusion", "date": (now - timedelta(hours=5)).isoformat()})
    picks = {sp.pick_motif(cfg, {"posts": posted, "skipped": []}, random.Random(s), kind=None)["kind"]
             for s in range(40)}
    assert "illusion" not in picks
