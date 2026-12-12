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
    assert sq.MIN_SCORE == 7 and sp.TEMPLATE_TRIES == 2 and sp.MAX_REROLLS == 1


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


def test_clean_template_white_background_and_light_midtones(tmp_path):
    """Kontrastfilter (12.12.): Hintergrund rein weiss, Abstand Gesicht/Auge waechst."""
    import numpy as np
    import pytest
    from PIL import Image

    pytest.importorskip("cv2")
    import string_art as sa

    img = np.full((200, 200), 240, np.uint8)       # heller Studio-Hintergrund (leicht grau)
    img[40:160, 50:150] = 150                       # Gesicht (Mittelton)
    img[80:90, 70:90] = 20                          # Auge
    img[80:90, 110:130] = 20
    src, dst = tmp_path / "v.png", tmp_path / "f.png"
    Image.fromarray(img).save(src)
    bg_share = sa.clean_template(str(src), str(dst))
    out = np.asarray(Image.open(dst))
    assert 0.5 < bg_share < 0.8
    assert out[5, 5] == 255                         # Hintergrund weiss
    assert out[85, 80] < 40                         # Auge bleibt dunkel
    assert int(out[100, 100]) - int(out[85, 80]) > 150 - 20  # mehr Kontrast als vorher


def test_trends_rarely_and_enough_iconic_motifs():
    """Ohne Ruhm-Merkmal (Maske, Helm, Hut, Zeichnung) erkennt die Bild-KI kaum jemanden (12.12.):
    Trends seltener, genug freie Motive mit klarer Silhouette."""
    cfg = _cfg()
    w = cfg["weights"]
    assert w["trending"] <= 1 < w["superhero"]
    for mid in ("stormtrooper", "jack_skellington", "panda", "zebra", "chaplin", "thescream"):
        assert any(m["id"] == mid for m in cfg["motifs"]), mid
    assert "ONE instantly recognisable graphic feature" in sp.TREND_PROMPT


def test_prompts_ask_for_light_faces_not_deep_shadows():
    m = {"kind": "superhero", "subject": "Batman"}
    p = sp.prompt_for(m)
    assert "deep shadows" not in p and "no large dark shadows" in p
    assert "solid black" in sp.prompt_for({"kind": "animal", "subject": "a panda"})


def test_fallback_pattern_when_no_motif_is_recognisable(tmp_path, monkeypatch):
    """12.12.: alle Motive unter der Qualitaetsgrenze -> kein Post. Jetzt: Muster als Ersatz."""
    import sys

    log_path = tmp_path / "log.json"
    log_path.write_text(json.dumps({"posts": [], "skipped": []}))
    monkeypatch.setattr(sp, "LOG", str(log_path))
    monkeypatch.setattr(sp, "telegram", lambda: None)
    monkeypatch.setattr(sp, "trending_motifs", lambda avoid: [])
    out = tmp_path / "out.txt"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))

    def produce(m, rng, workdir, notify=None):
        if m["kind"] != "illusion":
            raise sp.QualityError(f"{m['title']}: 4/10")
        video = os.path.join(workdir, "reel.mp4")
        return video, {"motif": m["id"], "kind": m["kind"]}

    monkeypatch.setattr(sp, "produce", produce)
    target = (datetime.now(timezone.utc) + timedelta(hours=1)).strftime("%H:%M")
    monkeypatch.setattr(sys, "argv", ["string_post.py", "--target", target, "--out", str(tmp_path)])
    sp.main()
    res = out.read_text()
    assert "publish=true" in res
    log = json.loads(log_path.read_text())
    assert log["posts"][-1]["kind"] == "illusion" and log["posts"][-1]["fallback"]
    assert len([e for e in log["skipped"] if e.get("reason") == "quality"]) == sp.MAX_REROLLS + 1


def test_fallback_pattern_waits_for_telegram_decision(tmp_path, monkeypatch):
    """12.12.: das Ersatz-Muster wurde sofort gepostet (zwei Stunden vor dem Termin). Jetzt geht es
    wie jedes Motiv per Telegram zur Freigabe; ❌ heisst: kein Post."""
    import sys

    import people_review as pr

    log_path = tmp_path / "log.json"
    log_path.write_text(json.dumps({"posts": [], "skipped": []}))
    monkeypatch.setattr(sp, "LOG", str(log_path))
    monkeypatch.setattr(sp, "trending_motifs", lambda avoid: [])
    asked = []

    class TG:
        chat_id = "1"

        def skip_old_updates(self):
            pass

        def call(self, *a, **k):
            return {}

        def send_video(self, path, caption, tok):
            asked.append(caption)
            return 1

        def wait_for_decision(self, tok, deadline):
            return pr.REJECT

        def set_status(self, msg, text):
            pass

    monkeypatch.setattr(sp, "telegram", lambda: TG())
    out = tmp_path / "out.txt"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))

    def produce(m, rng, workdir, notify=None):
        if m["kind"] != "illusion":
            raise sp.QualityError(f"{m['title']}: 4/10")
        return os.path.join(workdir, "reel.mp4"), {"motif": m["id"], "kind": m["kind"], "caption": "c"}

    monkeypatch.setattr(sp, "produce", produce)
    target = (datetime.now(timezone.utc) + timedelta(hours=1)).strftime("%H:%M")
    monkeypatch.setattr(sys, "argv", ["string_post.py", "--target", target, "--out", str(tmp_path)])
    sp.main()
    assert len(asked) == 1 and "publish=false" in out.read_text()
    assert "publish=true" not in out.read_text()
    assert not json.loads(log_path.read_text())["posts"]


def test_graphic_template_and_eye_filter(tmp_path):
    """Vorbearbeitung: Hintergrund weiss; Augen: Pupille schwarz, Iris grau, Augenweiss hell."""
    import numpy as np
    import string_art as sa
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (400, 400), (245, 245, 245))
    d = ImageDraw.Draw(img)
    d.ellipse([100, 60, 300, 340], fill=(150, 140, 135))
    d.ellipse([140, 150, 190, 180], fill=(60, 90, 160))
    d.ellipse([210, 150, 260, 180], fill=(60, 90, 160))
    src, flt, eyes = tmp_path / "s.png", tmp_path / "f.png", tmp_path / "e.png"
    img.save(src)
    assert sa.graphic_template(str(src), str(flt)) > 0.3
    a = np.asarray(Image.open(flt))
    assert a[5, 5] == 255 and a[200, 200] < 255

    pts = np.zeros((478, 2))
    for cx, (contour, iris) in zip((165, 235), sa.EYE_POINTS):
        ang = np.linspace(0, 2 * np.pi, len(contour), endpoint=False)
        pts[contour] = np.c_[cx + 25 * np.cos(ang), 165 + 12 * np.sin(ang)]
        pts[iris[0]] = (cx, 165)
        pts[iris[1:]] = [(cx + 9, 165), (cx, 156), (cx - 9, 165), (cx, 174)]
    assert sa.detail_eyes(str(src), str(flt), str(eyes), points=pts) == 2
    e = np.asarray(Image.open(eyes))
    assert e[165, 165] == 0                      # Pupille schwarz
    assert e[165, 171] == sa.IRIS_LIGHT          # blaue Iris -> hellgrau
    assert e[165, 182] == 235                    # Augenweiss


def test_eye_filter_without_face_keeps_template(tmp_path, monkeypatch):
    import numpy as np
    import string_art as sa
    from PIL import Image

    monkeypatch.setattr(sa, "face_points", lambda path: None)
    src = tmp_path / "s.png"
    Image.fromarray(np.full((50, 50), 128, np.uint8)).save(src)
    assert sa.detail_eyes(str(src), str(src), str(tmp_path / "o.png")) == 0
