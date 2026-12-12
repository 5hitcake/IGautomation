"""Qualitaetscheck der Fadenbild-Posts: Bild-KI bewertet, schlechte Vorlagen werden ersetzt."""
import random

import pytest
import string_post as sp
import string_quality as sq
from PIL import Image


@pytest.fixture
def board(tmp_path):
    p = tmp_path / "board.png"
    Image.new("RGBA", (400, 400), (200, 200, 200, 255)).save(p)
    return str(p)


def test_parse_answer_with_text_around():
    res = sq.parse_answer('Sure! {"seen": "a lion face", "score": 8, "problem": ""} hope that helps')
    assert res == {"seen": "a lion face", "score": 8.0, "match": 8.0, "problem": ""}
    assert sq.parse_answer('{"seen": "x", "score": 42}')["score"] == 10.0
    with pytest.raises(ValueError):
        sq.parse_answer("no json here")


def test_check_pass_fail_and_unavailable(board):
    good = sq.check("Lion", "animal", board, askers=[("fake", lambda p, j: '{"seen": "lion", "score": 8}')])
    assert good["ok"] is True and good["by"] == "fake"
    bad = sq.check("Bald Eagle", "animal", board,
                   askers=[("fake", lambda p, j: '{"seen": "dark blob", "score": 2, "problem": "no head"}')])
    assert bad["ok"] is False and bad["seen"] == "dark blob"

    def boom(p, j):
        raise RuntimeError("offline")
    # erste KI faellt aus -> zweite wird gefragt
    second = sq.check("Lion", "animal", board, askers=[("a", boom), ("b", lambda p, j: '{"score": 7}')])
    assert second["ok"] is True and second["by"] == "b"
    # gar keine KI erreichbar -> blockiert nicht
    none = sq.check("Lion", "animal", board, askers=[("a", boom)])
    assert none["ok"] is None and "offline" in none["problem"]
    assert "nicht verfügbar" in sq.summary(none) and "8.0/10" in sq.summary(good)


def test_prompt_does_not_leak_title_before_blind_description():
    text = sq.PROMPT.format(title="Batman", hint="x")
    assert text.index("describe") < text.index("Batman")


def _patch(monkeypatch, tmp_path, scores):
    calls = {"templates": 0, "notes": []}

    def fake_template(m, path, rng):
        calls["templates"] += 1
        return "fake"
    monkeypatch.setattr(sp, "make_template", fake_template)
    monkeypatch.setattr(sp, "build_spec", lambda m, t, rng: ({"nails": [], "segs": []}, "circle"))
    import selfie_art
    monkeypatch.setattr(selfie_art, "board_png", lambda *a, **k: None)
    it = iter(scores)
    monkeypatch.setattr(sq, "check", lambda title, kind, path: (
        lambda s: {"ok": None if s is None else s >= sq.MIN_SCORE, "score": s, "seen": "x", "problem": "p"}
    )(next(it)))
    return calls


def test_bad_template_is_replaced(monkeypatch, tmp_path):
    calls = _patch(monkeypatch, tmp_path, [3, 8])
    m = {"id": "eagle", "title": "Eagle", "kind": "animal"}
    *_, q = sp.quality_checked_spec(m, random.Random(1), str(tmp_path), calls["notes"].append)
    assert calls["templates"] == 2 and q["score"] == 8
    assert "nicht gut genug" in calls["notes"][0] and "neue Vorlage" in calls["notes"][0]


def test_unrecognisable_motif_raises_for_next_motif(monkeypatch, tmp_path):
    calls = _patch(monkeypatch, tmp_path, [2, 4, 5])
    m = {"id": "eagle", "title": "Eagle", "kind": "animal"}
    with pytest.raises(sp.QualityError, match="5.0/10"):
        sp.quality_checked_spec(m, random.Random(1), str(tmp_path), calls["notes"].append)
    assert calls["templates"] == sp.TEMPLATE_TRIES and "anderes Motiv" in calls["notes"][-1]


def test_check_unavailable_does_not_block(monkeypatch, tmp_path):
    calls = _patch(monkeypatch, tmp_path, [None])
    *_, q = sp.quality_checked_spec({"id": "a", "title": "A", "kind": "animal"}, random.Random(1),
                                    str(tmp_path))
    assert q["ok"] is None and calls["templates"] == 1


def test_animals_only_on_round_board(tmp_path, monkeypatch):
    import string_art as sa
    monkeypatch.setattr(sa, "style_portrait", lambda *a, **k: {})
    monkeypatch.setattr(sp, "emphasize_eyes", lambda t: (t, None))
    monkeypatch.setattr(sa, "clean_template", lambda *a, **k: 0.0)
    shapes = {sp.build_spec({"kind": "animal"}, "x", random.Random(s))[1] for s in range(40)}
    assert shapes == {"circle"}


def test_decimal_scores_between_six_and_seven(board):
    ask = lambda score: [("fake", lambda p, j: '{"seen": "x", "score": %s}' % score)]  # noqa: E731
    assert sq.check("A", "animal", board, askers=ask(5.9))["ok"] is False
    assert sq.check("A", "animal", board, askers=ask(6.0))["ok"] is True
    assert "6.0/10" in sq.summary(sq.check("A", "animal", board, askers=ask(6.0)))
    assert "one decimal" in sq.PROMPT


def test_two_part_rating_quality_and_match(board):
    def ask(q, m):
        return [("fake", lambda p, j: '{"seen": "face", "quality": %s, "match": %s}' % (q, m))]
    assert sq.check("A", "superhero", board, askers=ask(7.5, 6))["ok"] is True     # klar + passt
    assert sq.check("A", "superhero", board, askers=ask(7.5, 3))["ok"] is False    # klar, aber falsch
    assert sq.check("A", "superhero", board, askers=ask(5.5, 9))["ok"] is False    # passt, aber unklar
    res = sq.check("A", "superhero", board, askers=ask(7.5, 6))
    assert "Qualität 7.5/10" in sq.summary(res) and "passt 6.0/10" in sq.summary(res)
    assert "never mark it down for missing colours" in sq.PROMPT
    assert "two seconds" not in sq.PROMPT  # alte, zu strenge Frage
