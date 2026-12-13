import json
import shutil
import subprocess

import pytest
import string_queue as q
from PIL import Image


def test_reveal_caption_replaces_hook():
    post = {"title": "Batman", "kind": "superhero", "teased": True,
            "caption": "360 nails. Can you tell who it is? 👀\n\n360 nails · 4812 lines.\n\nWho next? 👇"}
    cap = q.reveal_caption(post)
    assert cap.startswith("Did you guess it? It's Batman! 🎯") and "360 nails · 4812 lines." in cap
    assert "Can you tell" not in cap
    # Muster: keine Raetsel-Aufloesung, normale Caption bleibt
    pattern = {"title": "Wormhole", "kind": "illusion", "caption": "Only threads 🤯"}
    assert q.reveal_caption(pattern) == "Only threads 🤯"


def test_teaser_time_not_too_revealing():
    assert q.TEASER_PROGRESS <= 0.7  # 0.88 zeigte Wolverine schon zu deutlich
    assert q.teaser_time(30.6) == pytest.approx(30.6 - 5 - 18 * (1 - q.TEASER_PROGRESS))


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg fehlt (CI installiert es erst spaeter)")
def test_reveal_then_enqueue_flow(tmp_path, monkeypatch):
    monkeypatch.setattr(q, "QUEUE_DIR", str(tmp_path / "queue"))
    monkeypatch.setattr(q, "QUEUED", str(tmp_path / "queue" / "queued.json"))
    out = tmp_path / "out"
    out.mkdir()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=270x480:rate=10",
                    "-t", "3", str(out / "reel_x.mp4")], check=True)
    (out / "next_post.json").write_text(json.dumps(
        {"type": "reel", "file": "reel_x.mp4", "caption": "Hook\n\nBody", "title": "X", "kind": "icon"}))
    q.cmd_reveal(str(out))  # leere Warteschlange: keine Aufloesung
    assert not (out / "reveal_post.json").exists()
    q.cmd_enqueue(str(out))
    assert not (out / "teaser_story.json").exists()  # zum Termin keine Raetsel-Story mehr
    q.cmd_teaser(str(out))  # abends direkt nach dem Einreihen: Raetsel-Story (24 h vorher)
    story = json.loads((out / "teaser_story.json").read_text())
    assert story["type"] == "story" and Image.open(out / story["file"]).size == (1080, 1920)
    (out / "teaser_story.json").unlink()
    q.cmd_teaser(str(out))  # nur einmal pro Reel
    assert not (out / "teaser_story.json").exists()
    q.cmd_reveal(str(out))  # Mittags-Termin: Aufloesung des eingereihten Reels
    reveal = json.loads((out / "reveal_post.json").read_text())
    assert reveal["type"] == "reel" and reveal["file"] == "reel_x.mp4"
    assert reveal["caption"].startswith("Did you")


def test_reel_without_riddle_keeps_normal_caption():
    post = {"title": "Batman", "kind": "superhero", "caption": "Hook\n\nBody"}
    assert q.reveal_caption(post) == "Hook\n\nBody"  # Abend-Reel: kein Quiz -> kein "Did you guess"


def test_illusion_gets_no_riddle_story(tmp_path, monkeypatch):
    monkeypatch.setattr(q, "QUEUE_DIR", str(tmp_path / "queue"))
    monkeypatch.setattr(q, "QUEUED", str(tmp_path / "queue" / "queued.json"))
    out = tmp_path / "out"
    out.mkdir()
    (out / "teaser_story.json").write_text("{}")  # Rest eines frueheren Laufs
    (out / "next_post.json").write_text(json.dumps(
        {"type": "reel", "file": "reel_w.mp4", "caption": "c", "title": "Wormhole", "kind": "illusion"}))
    q.cmd_enqueue(str(out))
    assert not (out / "teaser_story.json").exists()
    assert json.loads((tmp_path / "queue" / "queued.json").read_text())["title"] == "Wormhole"


def test_no_riddle_story_for_patterns(tmp_path, monkeypatch):
    monkeypatch.setattr(q, "QUEUE_DIR", str(tmp_path / "queue"))
    monkeypatch.setattr(q, "QUEUED", str(tmp_path / "queue" / "queued.json"))
    (tmp_path / "queue").mkdir()
    (tmp_path / "queue" / "queued.json").write_text(json.dumps({"file": "w.mp4", "kind": "illusion"}))
    out = tmp_path / "out"
    out.mkdir()
    (out / "w.mp4").write_bytes(b"x")
    q.cmd_teaser(str(out))
    assert not (out / "teaser_story.json").exists()


def test_noon_posts_directly_and_keeps_the_evening_queue(tmp_path, monkeypatch):
    monkeypatch.setattr(q, "QUEUE_DIR", str(tmp_path / "queue"))
    monkeypatch.setattr(q, "QUEUED", str(tmp_path / "queue" / "queued.json"))
    (tmp_path / "queue").mkdir()
    queued = {"file": "evening.mp4", "kind": "superhero", "title": "Yoda", "teased": True}
    (tmp_path / "queue" / "queued.json").write_text(json.dumps(queued))
    out = tmp_path / "out"
    out.mkdir()
    (out / "next_post.json").write_text(json.dumps({"file": "noon.mp4", "caption": "Hook\n\nBody",
                                                    "title": "Batman", "kind": "superhero"}))
    q.cmd_direct(str(out))
    post = json.loads((out / "reveal_post.json").read_text())
    assert post["file"] == "noon.mp4" and post["caption"] == "Hook\n\nBody"  # normal, kein Quiz
    assert json.loads((tmp_path / "queue" / "queued.json").read_text()) == queued  # Abend unveraendert


def test_workflow_queue_only_in_the_evening():
    import os
    wf = open(os.path.join(os.path.dirname(__file__), "..", ".github", "workflows", "string_art.yml"),
              encoding="utf-8").read()
    assert '!= "17:07" ]' in wf and "string_queue.py direct" in wf
    assert '[ -n "$QUEUED" ] && push string-art-queue' in wf


def test_evening_posts_riddle_story_24h_ahead():
    import os
    wf = open(os.path.join(os.path.dirname(__file__), "..", ".github", "workflows", "string_art.yml"),
              encoding="utf-8").read()
    evening = wf.split('!= "17:07" ]', 1)[1].split("- name:", 1)[0]
    assert evening.index("enqueue") < evening.index("teaser")  # Story zeigt das neu eingereihte Reel
    assert "52 6 * * *" not in wf  # kein Morgen-Termin mehr
