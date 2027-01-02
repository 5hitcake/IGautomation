"""Fadenbild-Reels: Motivwahl, Texte, Zeitgeber-Termine und Workflow passen zusammen."""
import json
import os
import random
import re
from datetime import datetime, timedelta, timezone

import pytest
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
    supers = [m["id"] for m in cfg["motifs"] if m["kind"] == "superhero" and not m.get("season")]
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
        if m["kind"] == "illusion" or m.get("two_tone"):  # Zwei-Farben: eigener Prompt (schwarz/rot)
            continue
        p = sp.prompt_for(m)
        bg = "solid black" if m.get("bg") == "dark" else "white"  # weisse Masken: dunkler Grund
        assert "black and white" in p and bg in p.split("black and white", 1)[1]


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
    assert len(slots) == 3  # mittags, abends (Raetsel/Aufloesung), spaetabends Muster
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



def test_quality_bar_between_six_and_seven():
    import string_quality as sq
    assert sq.MIN_QUALITY == 6.0 and sq.MIN_MATCH == 5.0 and sp.TEMPLATE_TRIES == 3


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
        assert 150 < len(spec["segs"]) < 2500, m["id"]  # nicht zugewebt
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



def _run_all_quality_fail(tmp_path, monkeypatch, target):
    import sys

    log_path = tmp_path / "log.json"
    log_path.write_text(json.dumps({"posts": [], "skipped": []}))
    monkeypatch.setattr(sp, "LOG", str(log_path))
    monkeypatch.setattr(sp, "telegram", lambda: None)
    monkeypatch.setattr(sp, "trending_motifs", lambda avoid: [])
    monkeypatch.setattr(sp, "special_for", lambda *a, **k: None)  # unabhaengig vom heutigen Datum
    monkeypatch.setattr(sp, "QUALITY_TIME_RESERVE", timedelta(days=-2))  # unabhaengig von der Uhrzeit
    monkeypatch.setattr(sp, "READY", str(tmp_path / "ready.json"))  # echtes ready.json nicht anfassen
    # unabhaengig von der Uhrzeit: kurz vor dem Termin (z. B. 17:00 UTC fuer 17:07) bricht main() sonst
    # wegen "Keine Zeit mehr" vorzeitig ab
    monkeypatch.setattr(sp, "QUALITY_TIME_RESERVE", sp.timedelta(days=-1))
    out = tmp_path / "out.txt"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))

    def produce(m, rng, workdir, notify=None):
        if m["kind"] != "illusion":
            raise sp.QualityError(f"{m['title']}: 4/10")
        return os.path.join(workdir, "reel.mp4"), {"motif": m["id"], "kind": m["kind"]}

    monkeypatch.setattr(sp, "produce", produce)
    monkeypatch.setattr(sys, "argv", ["string_post.py", "--target", target, "--out", str(tmp_path)])
    sp.main()
    return out.read_text(), json.loads(log_path.read_text())


def test_pattern_only_as_last_resort(tmp_path, monkeypatch):
    """24.12.: schon nach 4 nicht erkennbaren Motiven kam ein Muster. Jetzt erst nach allen
    weiteren Versuchen - als Notfall bleibt das Muster (Wunsch 26.12.)."""
    for target in ("11:07", "17:07"):
        res, log = _run_all_quality_fail(tmp_path, monkeypatch, target)
        assert "publish=true" in res
        assert log["posts"][-1]["kind"] == "illusion" and log["posts"][-1]["fallback"]
        assert len([e for e in log["skipped"] if e.get("reason") == "quality"]) == \
            sp.MAX_REROLLS + 1 + sp.MAX_QUALITY_FAILS


def test_template_style_matches_the_reference_posts():
    """Vorbilder 4.-10.12. (Iron Man, Husky, Marilyn, Darth Vader, Tiger): dramatisches Licht,
    tiefe Schatten, keine Zusaetze ('3D depth', 'bright even light'), kein Kontrastfilter."""
    import inspect
    for kind in ("superhero", "game", "icon", "trending"):
        p = sp.prompt_for({"kind": kind, "subject": "X"})
        assert "dramatic high-contrast" in p and "deep shadows" in p, kind
        assert "three-dimensional" not in p and "bright even" not in p, kind
    assert "dramatic high-contrast" in sp.prompt_for({"kind": "animal", "subject": "X"})
    assert sp.CROP_SCALE == 0.85
    assert "clean_template" not in inspect.getsource(sp.build_spec)
    assert "live-action" in sp.TREND_PROMPT  # Figuren weiterhin in der Realfilm-Version


def test_quality_check_insists_on_visible_eyes():
    import string_quality as sq
    assert "EYES" in sq.PROMPT and "quality below 6" in sq.PROMPT


def test_eyes_emphasized_on_ai_templates(tmp_path):
    """Selfie-Augenlogik auch fuer KI-Vorlagen: Gesicht gefunden -> Augen betont + gewichtet;
    kein Gesicht (Maske, Helm) -> Vorlage unveraendert."""
    import pytest
    from PIL import Image, ImageOps
    pytest.importorskip("cv2")
    src_img = os.path.join(ROOT, "assets", "string_art", "motifs", "real_face_woman.jpg")
    face = ImageOps.fit(Image.open(src_img), (1024, 1024), centering=(0.5, 0.4))
    p = tmp_path / "t.png"
    face.save(p)
    src, w = sp.emphasize_eyes(str(p))
    assert src.endswith("_augen.png") and w is not None and w.max() > 2
    blank = tmp_path / "b.png"
    Image.new("L", (1024, 1024), 255).save(blank)
    assert sp.emphasize_eyes(str(blank)) == (str(blank), None)


def test_ready_reel_is_used_once(tmp_path, monkeypatch):
    ready_json = tmp_path / "ready.json"
    ready_json.write_text(json.dumps({"run_id": 1, "motif": "yoda"}))
    monkeypatch.setattr(sp, "READY", str(ready_json))
    dl = tmp_path / "dl" / "assets" / "string_art" / "out"
    dl.mkdir(parents=True)
    (dl / "reel_yoda_x.mp4").write_bytes(b"v")
    (dl / "next_post.json").write_text(json.dumps({"file": "reel_yoda_x.mp4", "motif": "yoda",
                                                   "kind": "superhero", "title": "Yoda", "caption": "c"}))
    out = tmp_path / "out"
    video, post, m = sp.load_ready(str(tmp_path / "dl"), str(out), _cfg())
    assert os.path.exists(video) and post["title"] == "Yoda" and m["id"] == "yoda"
    assert not ready_json.exists()  # nur einmal
    assert sp.load_ready(str(tmp_path / "dl"), str(out), _cfg()) is None


def test_live_action_characters_name_the_actor():
    """Gandalf 12.12. sah nicht nach dem Film aus: bei Figuren ohne Maske Schauspieler/Film nennen."""
    subj = {m["id"]: m.get("subject", "") for m in _cfg()["motifs"]}
    assert "Ian McKellen" in subj["gandalf"] and "Jenna Ortega" in subj["wednesday"]
    assert "Margot Robbie" in subj["harleyquinn"]


def test_eyes_lit_but_not_in_helmets_and_dark_background_for_white_masks():
    motifs = {m["id"]: m for m in _cfg()["motifs"]}
    assert "catchlight" in sp.prompt_for(motifs["tiger"])
    assert "catchlight" in sp.prompt_for(motifs["gandalf"])
    assert "catchlight" not in sp.prompt_for(motifs["darthvader"])  # bestes Vorbild unveraendert
    jack = sp.prompt_for(motifs["jack_skellington"])
    assert "solid black" in jack and "pure white" not in jack
    assert "pure white" in sp.prompt_for(motifs["batman"])
    assert "deep shadows" in sp.prompt_for(motifs["batman"])  # Stil der Vorbilder bleibt


def test_enqueue_ready_writes_next_post(tmp_path, monkeypatch):
    import sys
    ready_json = tmp_path / "ready.json"
    ready_json.write_text(json.dumps({"run_id": 1, "motif": "yoda"}))
    monkeypatch.setattr(sp, "READY", str(ready_json))
    log = tmp_path / "log.json"
    log.write_text(json.dumps({"posts": [], "skipped": []}))
    monkeypatch.setattr(sp, "LOG", str(log))
    dl = tmp_path / "dl"
    dl.mkdir()
    (dl / "reel_yoda.mp4").write_bytes(b"v")
    (dl / "next_post.json").write_text(json.dumps({"file": "reel_yoda.mp4", "motif": "yoda",
                                                   "kind": "superhero", "title": "Yoda", "caption": "c"}))
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["x", "--enqueue-ready", "--ready-dir", str(dl), "--out", str(out)])
    sp.main()
    assert json.loads((out / "next_post.json").read_text())["title"] == "Yoda"
    assert (out / "reel_yoda.mp4").exists() and not ready_json.exists()
    assert json.loads(log.read_text())["posts"][-1]["id"] == "yoda"  # nie doppelt


def test_pattern_slot_every_day_never_at_noon_or_evening(monkeypatch):
    monkeypatch.setattr(sp, "trending_motifs", lambda avoid: [])
    monkeypatch.setattr(sp, "special_for", lambda *a, **k: None)  # unabhaengig vom heutigen Datum
    cfg = _cfg()
    now = datetime.now(timezone.utc)
    posted = [{"id": i, "date": (now - timedelta(days=30)).isoformat()} for i in cfg.get("start_queue", [])]
    log = {"posts": posted, "skipped": []}
    for slot in ("noon", "evening"):  # Muster haben ihren eigenen Termin
        kinds = {sp.pick_motif(cfg, log, random.Random(s), slot=slot)["kind"] for s in range(30)}
        assert "illusion" not in kinds, slot
    # Muster-Termin: jeden Tag ein Muster, auch wenn gestern schon eines kam
    yesterday = [{"id": "iris", "kind": "illusion", "date": (now - timedelta(days=1)).isoformat()}]
    picks = {sp.pick_motif(cfg, {"posts": posted + yesterday}, random.Random(s), slot="pattern")["id"]
             for s in range(30)}
    pats = [m["id"] for m in cfg["motifs"] if m["kind"] == "illusion" and not m.get("season")]
    assert picks <= set(pats) and "iris" not in picks
    # am laengsten nicht gezeigte zuerst: alle bis auf zwei kamen zuletzt
    shown = [{"id": p, "kind": "illusion", "date": (now - timedelta(days=i + 1)).isoformat()}
             for i, p in enumerate(pats[:-2])]
    picks = {sp.pick_motif(cfg, {"posts": shown}, random.Random(s), slot="pattern")["id"] for s in range(30)}
    assert picks <= {pats[-1], pats[-2], pats[-3]}
    # Reroll schliesst das abgelehnte Muster aus
    assert sp.pick_motif(cfg, log, random.Random(1), slot="pattern", exclude=pats[:-1])["id"] == pats[-1]


def test_christmas_specials():
    cfg = _cfg()
    log = {"posts": [], "skipped": []}
    advent = datetime(2026, 12, 20, 10, tzinfo=timezone.utc)
    noon = sp.special_for(cfg, "noon", log, advent)
    assert noon["id"] == "xmas_tree_3d" and "4th Advent" in noon["special"]
    # abends wird das Motiv fuer MORGEN Abend eingereiht (Raetsel-Story 24 h vorher)
    eve = sp.special_for(cfg, "evening", log, datetime(2026, 12, 19, 16, tzinfo=timezone.utc))
    assert eve["id"] == "grinch"
    assert sp.special_for(cfg, "noon", log, datetime(2026, 12, 21, 10, tzinfo=timezone.utc)) is None
    done = {"posts": [{"id": "xmas_tree_3d", "date": advent.isoformat()}]}
    assert sp.special_for(cfg, "noon", done, advent) is None  # nie doppelt
    cap = sp.caption_for(noon, {"nails": [0] * 240, "segs": [0] * 900})
    assert "4th Advent special" in cap and "#advent" in cap
    # Saison-Motive nie im normalen Mix
    normal = {sp.pick_motif(cfg, {"posts": [{"id": i, "date": advent.isoformat()}
                                            for i in cfg["start_queue"]]}, random.Random(s))["id"]
              for s in range(60)}
    assert not normal & {m["id"] for m in cfg["motifs"] if m.get("season")}
    xmas = datetime(2026, 12, 25, 10, tzinfo=timezone.utc)
    assert sp.special_for(cfg, "noon", log, xmas) is None  # Weihnachts-Mandala nicht mehr mittags
    assert sp.special_for(cfg, "pattern", log, xmas)["id"] == "xmas_mandala"
    for mid in ("xmas_mandala", "spider_web"):
        m = next(x for x in cfg["motifs"] if x["id"] == mid)
        spec, shape = sp.build_spec(m, None, random.Random(1))
        assert shape == "circle" and len(spec["segs"]) > 150



def test_occasion_dates_are_computed_every_year():
    d26, d27 = sp.occasion_dates(2026), sp.occasion_dates(2027)
    assert str(d26["easter"]) == "2026-04-05" and str(d27["easter"]) == "2027-03-28"
    assert str(d26["advent4"]) == "2026-12-20" and str(d27["advent1"]) == "2027-11-28"
    assert str(d27["carnival"]) == "2027-02-08"            # Rosenmontag
    assert str(d27["mothers_day"]) == "2027-05-09" and str(d27["thanksgiving"]) == "2027-11-25"


def test_every_occasion_motif_exists_and_builds():
    cfg = _cfg()
    ids = {m["id"]: m for m in cfg["motifs"]}
    for key, occ in cfg["occasions"].items():
        for slot in ("noon", "evening", "pattern"):
            if occ.get(slot):
                m = ids[occ[slot]]
                assert (m["kind"] == "illusion") == (slot == "pattern"), (key, slot)  # Muster nur spaetabends
                if m["kind"] == "illusion":
                    spec, _ = sp.build_spec(m, None, random.Random(1))
                    assert 150 < len(spec["segs"]) < 2500, m["id"]
                else:
                    assert m["subject"] and m["kind"] in ("superhero", "icon", "animal", "object", "game")


def test_specials_from_occasions_and_yearly_repeat():
    cfg = _cfg()
    log = {"posts": [], "skipped": []}
    hallo = datetime(2027, 10, 31, 10, tzinfo=timezone.utc)
    assert sp.special_for(cfg, "pattern", log, hallo)["id"] == "spider_web"  # Muster-Termin
    assert sp.special_for(cfg, "noon", log, hallo) is None
    # abends am 30.10. wird schon das Halloween-Abend-Motiv eingereiht (Raetsel-Story 24 h vorher)
    assert sp.special_for(cfg, "evening", log, hallo - timedelta(days=1))["id"] == "frankenstein"
    # 2026: Nikolaus = 2. Advent -> der Advent gewinnt
    assert sp.special_for(cfg, "noon", log, datetime(2026, 12, 6, 10, tzinfo=timezone.utc))["id"] == "snowman"
    # im naechsten Jahr darf der Weihnachtsbaum wiederkommen, im selben Advent nicht
    tree_2026 = {"posts": [{"id": "xmas_tree_3d", "date": "2026-12-20T11:07:00+00:00"}]}
    adv4_27 = datetime(2027, 12, 19, 10, tzinfo=timezone.utc)
    assert sp.special_for(cfg, "noon", tree_2026, adv4_27)["id"] == "xmas_tree_3d"
    assert sp.special_for(cfg, "noon", tree_2026, datetime(2026, 12, 20, 12, tzinfo=timezone.utc)) is None
    bauble = sp.prompt_for(next(m for m in cfg["motifs"] if m["id"] == "xmas_ornament"))
    assert "object fills most of the frame" in bauble and "catchlight" not in bauble


def test_two_tone_black_and_red(tmp_path):
    import numpy as np
    import string_art as sa
    from PIL import Image
    img = np.full((400, 400, 3), 12, np.uint8)
    img[120:280, 120:280] = (200, 30, 40)          # rotes Quadrat auf Schwarz
    p = tmp_path / "t.png"
    Image.fromarray(img).save(p)
    spec = sa.style_two_tone(str(p), shape="circle", center=(0.5, 0.5), scale=1.0)
    colors = {c for _, _, c in spec["segs"]}
    assert colors == {0, 1} and spec["colors"][1] == (200, 25, 40)
    m = next(x for x in _cfg()["motifs"] if x["id"] == "heart_3d")
    prompt = sp.prompt_for(m)
    assert "red and black" in prompt and "pure black background" in prompt


def test_promo_replaces_pattern_slot_once(tmp_path):
    cfg = _cfg()
    p = cfg["promos"][0]
    assert os.path.exists(os.path.join(ROOT, p["video"]))
    day = datetime.fromisoformat(p["date"]).replace(hour=21, tzinfo=timezone.utc)
    log = {"posts": []}
    assert sp.load_promo(cfg, "noon", log, str(tmp_path), day) is None  # nur im eigenen Termin
    assert sp.load_promo(cfg, p["slot"], log, str(tmp_path), day - timedelta(days=1)) is None
    video, post, m = sp.load_promo(cfg, p["slot"], log, str(tmp_path), day)
    assert os.path.exists(video) and post["file"] == os.path.basename(video)
    assert "link in bio" in post["caption"].lower() and m["kind"] == "promo"
    done = {"posts": [{"id": p["id"], "date": day.isoformat()}]}
    assert sp.load_promo(cfg, p["slot"], done, str(tmp_path), day) is None  # nie doppelt


def test_riddles_only_for_people(monkeypatch, tmp_path):
    """25.12.: Raetsel nur bei Personen - abends keine Tiere/Bauwerke/Dinge/Muster."""
    import string_queue as sq
    monkeypatch.setattr(sp, "special_for", lambda *a, **k: None)
    monkeypatch.setattr(sp, "trending_motifs", lambda avoid: [
        {"id": "trend_cat", "kind": "animal", "title": "Cat", "subject": "a cat"},
        {"id": "trend_person", "kind": "trending", "title": "Someone", "subject": "someone"}])
    cfg = _cfg()
    now = datetime.now(timezone.utc)
    log = {"posts": [{"id": i, "date": (now - timedelta(days=30)).isoformat()} for i in cfg["start_queue"]]}
    kinds = {sp.pick_motif(cfg, log, random.Random(s), slot="evening")["kind"] for s in range(60)}
    assert kinds and kinds <= set(sp.RIDDLE_KINDS)
    assert set(sq.RIDDLE_KINDS) == set(sp.RIDDLE_KINDS)
    queued = tmp_path / "queued.json"
    (tmp_path / "reel.mp4").write_bytes(b"x")
    monkeypatch.setattr(sq, "QUEUED", str(queued))
    for kind in ("illusion", "animal", "object"):
        queued.write_text(json.dumps({"file": "reel.mp4", "kind": kind}))
        monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
        sq.cmd_teaser(str(tmp_path))
        assert not (tmp_path / "teaser_story.json").exists(), kind


def test_wiki_photo_licenses_and_credit():
    import wiki_photo as wp
    for ok in ("Public domain", "CC0", "CC BY 2.0", "CC BY-SA 4.0", "CC BY-SA 3.0 de"):
        assert wp.license_ok(ok), ok
    for bad in ("Fair use", "CC BY-NC 4.0", "CC BY-ND 2.0", "CC BY-NC-SA 3.0", "", "All rights reserved"):
        assert not wp.license_ok(bad), bad
    assert not wp.license_ok("CC BY 2.0", nonfree_flag="true")
    pd = wp.credit_line({"artist": "Studio X", "license": "Public domain"})
    by = wp.credit_line({"artist": "Gage Skidmore", "license": "CC BY-SA 3.0"})
    assert "public domain" in pd and "Gage Skidmore" in by and "CC BY-SA 3.0" in by and "adapted" in by
    assert wp.clean("<a href='x'>Gage&nbsp;Skidmore</a>\n") == "Gage Skidmore"


def test_real_people_use_photo_and_credit(monkeypatch, tmp_path):
    """Stallone/Eastwood 25./26.12.: KI-Vorlage traf das Gesicht nicht -> echtes Foto, Credit in Caption."""
    cfg = _cfg()
    icons = {m["id"]: m for m in cfg["motifs"]}
    assert icons["einstein"]["wiki"] == "Albert Einstein" and "wiki" not in icons["batman"]
    trend = {"id": "trend_x", "kind": "trending", "trend": True, "title": "X", "subject": "X",
             "wiki": "X"}
    monkeypatch.setattr(sp, "photo_spec", lambda m, rng, w: None)
    with pytest.raises(sp.QualityError):  # kein freies Foto -> nie eine KI-Fantasieperson
        sp.quality_checked_spec(trend, random.Random(1), str(tmp_path))
    cap = sp.caption_for(icons["einstein"], {"nails": [0] * 360, "segs": [0] * 4000},
                         credit="📷 Reference photo: Someone (public domain, Wikimedia Commons)")
    assert "Reference photo" in cap and cap.rstrip().split("\n")[-1].startswith("#")


def test_catalog_exhausted_takes_least_recent_not_random(monkeypatch):
    """31.12.: Katalog fuer abends aufgebraucht -> zufaelliges Motiv (Yoda zum 3. Mal). Jetzt das am
    laengsten nicht gezeigte - und genug neue Motive im Katalog."""
    monkeypatch.setattr(sp, "special_for", lambda *a, **k: None)
    monkeypatch.setattr(sp, "trending_motifs", lambda avoid: [])
    cfg = _cfg()
    persons = [m for m in cfg["motifs"] if m["kind"] in sp.RIDDLE_KINDS and not m.get("season")
               and m["id"] not in cfg["start_queue"]]
    assert len(persons) >= 80 and len({m["id"] for m in cfg["motifs"]}) == len(cfg["motifs"])
    now = datetime.now(timezone.utc)
    # alle Personen gepostet, "oldest" vor 90 Tagen, der Rest in den letzten Wochen
    posts = [{"id": m["id"], "date": (now - timedelta(days=1 + i % 40)).isoformat()}
             for i, m in enumerate(persons)]
    posts[0]["date"] = (now - timedelta(days=90)).isoformat()
    posts += [{"id": q, "date": now.isoformat()} for q in cfg["start_queue"]]
    log = {"posts": posts, "skipped": []}
    picks = {sp.pick_motif(cfg, log, random.Random(s), slot="evening")["id"] for s in range(20)}
    assert persons[0]["id"] in picks and not picks & {p["id"] for p in posts[1:6]}
    assert all(m["kind"] in sp.RIDDLE_KINDS for m in cfg["motifs"] if m["id"] in picks)


def test_pick_motif_no_crash_when_only_zero_weight_kinds_left():
    # 31.12.: alle Kategorien mit Gewicht > 0 verbraucht, uebrig nur Gewicht 0 -> Absturz statt Notloesung
    cfg = {
        "weights": {"animal": 1, "building": 0},
        "motifs": [
            {"id": "owl", "kind": "animal", "title": "Owl", "subject": "owl", "tags": []},
            {"id": "tower", "kind": "building", "title": "Tower", "subject": "tower", "tags": []},
        ],
    }
    log = {"posts": [{"id": "owl", "date": "2026-12-01"}]}
    m = sp.pick_motif(cfg, log, random.Random(1), slot="noon")
    assert m["id"] in {"owl", "tower"}
