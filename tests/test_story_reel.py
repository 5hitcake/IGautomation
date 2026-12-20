import asyncio
import random
import shutil

import pytest
import story_reel as sr
from PIL import Image, ImageDraw


@pytest.mark.parametrize("account", sr.ACCOUNTS)
def test_content_is_valid(account):
    cfg, stories = sr.load_account(account)
    assert cfg["handle"].startswith("@")
    assert len(cfg["accent"]) == 3
    assert cfg.get("voiceover") is True and cfg["cta_voice"]
    assert len(stories) >= 15
    for s in stories:
        assert sr.validate_story(s) == [], (s["id"], sr.validate_story(s))


def test_validate_story_catches_problems():
    good = {
        "id": "ok_story",
        "hook": {"text": "Hook " * 10, "image": "x"},
        "scenes": [{"text": "wort " * 14, "image": "y"} for _ in range(8)],
        "tags": ["#grusel"],
    }
    assert sr.validate_story(good) == []
    bad = {**good, "id": "Böse ID", "scenes": good["scenes"][:3], "tags": ["kein hashtag"]}
    problems = " ".join(sr.validate_story(bad))
    assert "id" in problems and "Szenen" in problems and "Hashtag" in problems
    assert sr.validate_story({"id": "x"})  # Formatfehler statt Absturz


def test_skipped_stories_are_not_picked():
    stories = [{"id": "a"}, {"id": "b"}]
    assert sr.pick_story(stories, {"posted": [], "skipped": ["a"]})["id"] == "b"
    assert sr.unused_count(stories, {"posted": ["b"], "skipped": ["a"]}) == 0


def test_pick_story_order_and_cycle():
    stories = [{"id": "a"}, {"id": "b"}, {"id": "c"}]
    assert sr.pick_story(stories, {"posted": []})["id"] == "a"
    assert sr.pick_story(stories, {"posted": ["a"]})["id"] == "b"
    assert sr.pick_story(stories, {"posted": ["b", "a", "c"]})["id"] == "b"
    assert sr.pick_story(stories, {"posted": []}, story_id="c")["id"] == "c"
    with pytest.raises(SystemExit):
        sr.pick_story(stories, {}, story_id="x")


def test_parse_marked():
    assert sr.parse_marked("ein *ganz neues* Wort") == [
        ("ein", False),
        ("ganz", True),
        ("neues", True),
        ("Wort", False),
    ]


def test_fit_text_never_overflows_long_words():
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    font, lines = sr.fit_text("HUNDERTSIEBENUNDZWANZIGSTADIENUNTERSUCHUNGEN sind lang", "Bold", 82, 900, 6, d)
    assert max(w for _, w in lines) <= 900


def test_segments_one_image_per_scene_and_caption():
    cfg, stories = sr.load_account("horror")
    story = stories[0]
    segs = sr.build_segments(cfg, story, random.Random(1))
    assert segs[0]["kind"] == "hook" and segs[-1]["kind"] == "cta"
    assert len(segs) == len(story["scenes"]) + 2
    assert [s["image"] for s in segs[:-1]] == list(range(len(story["scenes"]) + 1))
    assert segs[-1]["image"] == 0  # Loop zurueck zum Titelbild
    assert len(sr.image_prompts(story)) == len(story["scenes"]) + 1
    caption = sr.build_caption(cfg, story, random.Random(1))
    assert "*" not in caption and cfg["handle"] in caption
    assert caption.count("#") <= 5


def test_map_word_times():
    b = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5]
    assert sr.map_word_times(b, 2, 4) == [1.0, 1.5, 2.0, 2.5]
    assert sr.map_word_times(b, 0, 3) == [0.0, 1.0, 2.0]
    assert sr.map_word_times([], 0, 3) == []


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg nicht installiert")
def test_voiceover_sets_durations_and_word_times(tmp_path):
    import subprocess

    async def fake_tts(text, voice, path, pitch=None):
        n = len(text.split())
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"sine=f=200:d={n / 2.5:.2f}:sample_rate=24000",
                path,
            ],
            check=True,
        )
        return [i / 2.5 for i in range(n)]

    cfg, stories = sr.load_account("mysteries")
    segs = sr.build_segments(cfg, stories[0], random.Random(3))
    for s in segs:
        s["speech"] = s.get("speech") or ""
    segs[-1]["speech"] = cfg["cta_voice"]
    track = sr.make_voiceover(segs, "x", str(tmp_path), tts=fake_tts)
    total = sr.timeline(segs)
    assert abs(sr.ffprobe_duration(track) - total) < 0.2
    for s in segs[:-1]:
        assert len(s["word_times"]) == sr.count_words(s)
        assert s["word_times"] == sorted(s["word_times"])
    assert sr.revealed_words(segs[1]["start"] + 0.01, segs[1]) <= 1
    assert sr.revealed_words(segs[1]["end"] - 0.01, segs[1]) == sr.count_words(segs[1])
    assert asyncio.iscoroutinefunction(sr._tts)


def test_text_card_and_frame():
    cfg, stories = sr.load_account("mysteries")
    segs = sr.build_segments(cfg, stories[0], random.Random(2))
    sr.timeline(segs)
    full = sr.render_text_card(segs[1], cfg["accent"])
    partial = sr.render_text_card(segs[1], cfg["accent"], revealed=2)
    assert full.size == (sr.W, sr.H) and full.getbbox() is not None
    assert full.tobytes() != partial.tobytes()
    base = sr.prepare_base(sr.fallback_background(cfg["accent"], 1), "warm")
    spans = sr.image_spans(segs)
    frame = sr.frame_at(
        1.0, spans, [base] * len(sr.image_prompts(stories[0])), Image.new("RGB", (sr.W, sr.H))
    )
    assert frame.size == (sr.W, sr.H)


def test_image_maker_dry_run_and_fallback(monkeypatch):
    assert sr.ImageMaker(dry_run=True).make("x", 1) == (None, "fallback")
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("POLLINATIONS_API_KEY", raising=False)
    assert sr.ImageMaker().make("x", 1) == (None, "fallback")


def test_parse_marked_attaches_punctuation():
    assert sr.parse_marked("Zelt *aufgeschlitzt*. Ende – gut") == [
        ("Zelt", False),
        ("aufgeschlitzt.", True),
        ("Ende", False),
        ("–", False),
        ("gut", False),
    ]


def test_voice_filter_dry_and_dark():
    dry = sr.voice_filter({"pitch_factor": 1.0, "echo": ""})
    assert "aecho" not in dry and "asetrate" not in dry
    dark = sr.voice_filter()
    assert "aecho" in dark and "asetrate" in dark


@pytest.mark.parametrize("account", sr.ACCOUNTS)
def test_tiktok_caption(account):
    cfg, stories = sr.load_account(account)
    for story in stories[:5]:
        cap = sr.build_tiktok_caption(cfg, story, random.Random(1))
        assert "*" not in cap and len(cap) <= 2200
        tags = [w for w in cap.split() if w.startswith("#")]
        assert 3 <= len(tags) <= 5 and len(set(tags)) == len(tags)
        assert cap.startswith(sr.strip_marks(story["hook"]["text"]))


def test_get_images_aborts_without_ai_images(tmp_path, monkeypatch):
    """Ohne Bild-Anbieter (Kontingent leer) kein bildloses Reel posten, sondern abbrechen."""
    monkeypatch.setattr(sr.ImageMaker, "make", lambda self, prompt, seed, ref_url=None: (None, "fallback"))
    cfg, stories = sr.load_account("horror")
    with pytest.raises(RuntimeError, match="NICHT gepostet"):
        sr.get_images(cfg, stories[0], str(tmp_path), dry_run=False, seed=1)
    images, sources = sr.get_images(cfg, stories[0], str(tmp_path), dry_run=True, seed=1)
    assert sources.count("fallback") == len(images)


def test_question_drives_comment_cta_and_spoken_outro():
    cfg, stories = sr.load_account("horror")
    story = dict(stories[0], question="Unfall oder Mord")
    sr.tidy_story(story)
    assert story["question"] == "Unfall oder Mord?"
    assert sr.validate_story(story) == []
    caption = sr.build_caption(cfg, story)
    assert "Unfall oder Mord? Schreib's in die Kommentare" in caption
    assert "Unfall oder Mord?" in sr.build_tiktok_caption(cfg, story)
    cta = sr.build_segments(cfg, story)[-1]
    assert cta["speech"].startswith("Unfall oder Mord? Schreib es in die Kommentare.")
    plain = {k: v for k, v in story.items() if k != "question"}
    assert sr.comment_cta(cfg, plain) in cfg["caption_cta"]
    assert sr.validate_story(dict(story, question="Das ist keine Frage.")) != []


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg fehlt")
def test_story_teaser_is_short_vertical_clip(tmp_path, monkeypatch):
    import json
    import subprocess

    import story_teaser as st

    acc_dir = tmp_path / "horror"
    acc_dir.mkdir()
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=1080x1920:d=20:r=30",
         "-f", "lavfi", "-i", "sine=f=220:d=20", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", str(acc_dir / "reel_x.mp4")],
        check=True,
    )  # fmt: skip
    (acc_dir / "next_post.json").write_text(
        json.dumps({"file": "reel_x.mp4", "branch": "story-media-horror", "story_id": "x", "duration": 20})
    )
    monkeypatch.setattr(sr, "OUT_ROOT", str(tmp_path))
    path, story = st.make_teaser("horror")
    assert story == {
        "type": "story", "file": "story_x.mp4", "branch": "story-media-horror", "account": "horror",
        "story_id": "x",
    }  # fmt: skip
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    assert abs(float(out.stdout) - st.TEASER_SECONDS) < 0.5
    assert json.loads((acc_dir / "next_story.json").read_text())["file"] == "story_x.mp4"


def _series_pair():
    cfg, stories = sr.load_account("horror")
    one = dict(stories[0], id="fall_teil1", series={"id": "fall", "part": 1, "of": 2},
               cliffhanger="Doch dann öffnete jemand die Tür.")  # fmt: skip
    two = dict(
        stories[1], id="fall_teil2", series={"id": "fall", "part": 2, "of": 2}, question="Mord oder Unfall?"
    )
    return cfg, one, two


def test_series_part_two_only_after_part_one():
    cfg, one, two = _series_pair()
    single = {"id": "einzel"}
    order = [one, two, single]
    assert sr.pick_story(order, {})["id"] == "fall_teil1"
    assert sr.pick_story(order, {"posted": ["fall_teil1"]})["id"] == "fall_teil2"
    # Teil 1 verworfen -> Teil 2 kommt nie
    assert sr.pick_story(order, {"skipped": ["fall_teil1"]})["id"] == "einzel"
    assert sr.unused_count(order, {"skipped": ["fall_teil1"]}) == 1
    # Teil 2 wartet hinter einer Einzelgeschichte, bis Teil 1 gepostet ist
    assert sr.pick_story([single, two, one], {"posted": ["einzel"]})["id"] == "fall_teil1"


def test_series_cliffhanger_outro_and_captions():
    cfg, one, two = _series_pair()
    segs = sr.build_segments(cfg, one)
    assert segs[0]["kicker"] == "Teil 1"
    assert segs[-1]["text"].startswith("Teil 2 folgt")
    assert segs[-1]["speech"].startswith("Doch dann öffnete jemand die Tür. Teil 2 kommt als Nächstes.")
    cap = sr.build_caption(cfg, one)
    assert "Teil 2 folgt" in cap and "für mehr" not in cap
    assert sr.build_segments(cfg, two)[0]["kicker"] == "Teil 2"
    assert "Teil 1 findest du im Profil. Mord oder Unfall?" in sr.build_caption(cfg, two)
    assert sr.validate_story(sr.tidy_story(dict(one))) == []


def test_original_photo_is_hook_and_reference_for_matching_scenes(tmp_path, monkeypatch):
    from io import BytesIO

    import original_image as oi

    cfg, stories = sr.load_account("mysteries")
    story = dict(next(s for s in stories if s["id"] == "lykurgos_becher"))
    original = {
        "url": "https://x/cup.jpg",
        "file": "Lycurgus cup.jpg",
        "author": "A",
        "license": "CC BY-SA 4.0",
        "description": "Roman glass cup",
    }
    story["_original"] = original
    buf = BytesIO()
    Image.new("RGB", (1200, 800), (90, 140, 60)).save(buf, "JPEG")
    monkeypatch.setattr(oi, "download", lambda url: buf.getvalue())
    refs = []

    def fake_make(self, prompt, seed, ref_url=None):
        refs.append(ref_url)
        return Image.new("RGB", (sr.GEN_W, sr.GEN_H)), "x"

    monkeypatch.setattr(sr.ImageMaker, "make", fake_make)
    images, sources = sr.get_images(cfg, story, str(tmp_path), dry_run=False, seed=1)
    assert sources[0] == "original" and images[0].size == (sr.GEN_W, sr.GEN_H)
    # Szenen mit "cup" bekommen das Foto als Vorlage - aber höchstens MAX_REF_SCENES
    assert refs.count("https://x/cup.jpg") == sr.MAX_REF_SCENES  # nie mehr, sonst gleiche Bilder
    assert sr.build_segments(cfg, story)[0]["kicker"] in cfg["kickers"]  # nie "Echtes Foto"
    assert "Wikimedia Commons (CC BY-SA 4.0)" in sr.build_caption(cfg, story)


def test_original_license_filter(monkeypatch):
    import original_image as oi

    def fake_get(url, params, retries=4):
        if "wikipedia" in url:
            return {"query": {"pages": [{"pageimage": "X.jpg"}]}}
        lic = fake_get.lic
        return {"query": {"pages": [{"imageinfo": [{"url": "u", "thumburl": "t", "mime": "image/jpeg",
                "descriptionurl": "d", "extmetadata": {"LicenseShortName": {"value": lic},
                "Artist": {"value": "<a>Hans</a>"}}}]}]}}  # fmt: skip

    monkeypatch.setattr(oi, "_get", fake_get)
    fake_get.lic = "CC BY-SA 3.0"
    assert oi.fetch_original("de", "T")["author"] == "Hans"
    fake_get.lic = "Fair use"
    assert oi.fetch_original("de", "T") is None


def test_horror_skips_photos_of_people(monkeypatch):
    import original_image as oi

    def fake_get(url, params, retries=4):
        if "wikipedia" in url:
            return {"query": {"pages": [{"pageimage": "X.jpg"}]}}
        return {"query": {"pages": [{"categories": [{"title": fake_get.cat}], "imageinfo": [{
            "url": "u", "thumburl": "t", "mime": "image/jpeg", "descriptionurl": "d",
            "extmetadata": {"LicenseShortName": {"value": "Public domain"}}}]}]}}  # fmt: skip

    monkeypatch.setattr(oi, "_get", fake_get)
    fake_get.cat = "Category:Portrait photographs of women"
    assert oi.fetch_original("de", "T", avoid_people=True) is None
    assert oi.fetch_original("de", "T") is not None
    fake_get.cat = "Category:Mountain passes in Russia"
    assert oi.fetch_original("de", "T", avoid_people=True) is not None


def test_female_protagonist_is_not_drawn_as_man():
    story = {
        "hook": {
            "text": "Eine Ärztin weigerte sich, Kinder zu töten.",
            "image": "a doctor in a hospital room",
        },
        "scenes": [
            {"text": "Liesel Deidesheimer blieb standhaft.", "image": "a doctor alone in a corridor, 1940s"},
            {"text": "Einer Frau fehlte die Zunge.", "image": "old soviet investigator in a dim room"},
            {"text": "Die Studentin Elisa reiste allein.", "image": "young traveler with a backpack"},
        ],
    }
    prompts = sr.image_prompts(story)
    assert prompts[0] == "a female doctor in a hospital room"
    assert prompts[1].startswith("a female doctor")
    assert prompts[2] == "old soviet investigator in a dim room"  # Ermittler bleibt unverändert
    assert prompts[3] == "young female traveler with a backpack"
    assert any("woman" in p for p in sr.validate_story({"id": "abc", **story}))


def test_kicker_fits_story():
    cfg, _ = sr.load_account("horror")
    solved = {"hook": {"text": "Ein Gletscher bricht ab."}, "scenes": [{"text": "Die Ursache war Hitze."}]}
    open_case = {
        "hook": {"text": "Sie verschwand spurlos."},
        "scenes": [{"text": "Der Fall ist bis heute ungeklärt."}],
    }
    for seed in range(30):
        rng = random.Random(seed)
        assert sr.pick_kicker(cfg, solved, rng) in cfg["kickers"]
        assert sr.pick_kicker(cfg, open_case, rng) in cfg["kickers"] + cfg["kickers_unsolved"]
    assert any(sr.pick_kicker(cfg, open_case, random.Random(s)) in cfg["kickers_unsolved"] for s in range(30))


def test_original_photo_fills_portrait_frame():
    img = sr.compose_original(Image.new("RGB", (2400, 1600), (10, 120, 200)))
    assert img.size == (sr.GEN_W, sr.GEN_H)
    assert img.getpixel((5, 5)) == img.getpixel(
        (sr.GEN_W - 5, sr.GEN_H - 5)
    )  # kein Rand/Unschärfe-Hintergrund


def test_reference_scenes_limited_and_spread():
    assert sr.limit_ref_scenes([0, 1, 2, 3, 4, 5]) == {0, 5}
    assert sr.limit_ref_scenes([2]) == {2}
    assert sr.limit_ref_scenes([]) == set()


def test_duplicate_image_is_regenerated(tmp_path, monkeypatch):
    cfg, stories = sr.load_account("mysteries")
    story = dict(stories[0])
    from PIL import ImageDraw as _D

    same = Image.new("RGB", (sr.GEN_W, sr.GEN_H), (20, 20, 20))
    _D.Draw(same).rectangle((100, 100, 500, 900), fill=(200, 160, 40))
    calls = []

    def fake_make(self, prompt, seed, ref_url=None):
        calls.append(prompt)
        if "different camera angle" in prompt:
            img = Image.new("RGB", (sr.GEN_W, sr.GEN_H), (20, 20, 20))
            _D.Draw(img).ellipse((50 + len(calls) * 7, 900, 700, 1300), fill=(30, 90, 200))
            return img, "neu"
        return same.copy(), "x"

    monkeypatch.setattr(sr.ImageMaker, "make", fake_make)
    images, sources = sr.get_images(cfg, story, str(tmp_path), dry_run=False, seed=1)
    assert sources[0] == "x" and all(s.endswith("(neu)") for s in sources[1:])
