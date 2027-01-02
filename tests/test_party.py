"""Party-Reels: jedes Minispiel simuliert vollstaendig und liefert eine gueltige Rangliste."""
import os
import re
import sys

import pytest

REPO = os.path.join(os.path.dirname(__file__), "..")
ROOT = os.path.join(REPO, "scripts", "party")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "games"))

pytest.importorskip("scipy")

from make_reel import GAMES, WEEK, load  # noqa: E402


@pytest.mark.parametrize("name", list(GAMES))
def test_game_simulates(name):
    game = load(name)
    res = game.simulate(3)
    assert sorted(res.ranking) == [0, 1, 2, 3]
    assert len(res.stats) == 4
    assert len(res.states) > 30
    st = res.states[-1]
    assert len(game.values(st)) == 4
    assert len(game.alive(st)) == 4
    ok, why = game.exciting(res)
    assert isinstance(ok, bool) and isinstance(why, str)


def test_week_has_seven_games():
    assert len(WEEK) == 7 and set(WEEK) == set(GAMES)
    assert sorted(load(n).NO for n in WEEK) == list(range(1, 8))


# --- Posten: Caption, Telegram-Klicks, Kommentar-Antworten, Zeitgeber -------------------------

def test_caption_and_week():
    import party_post as pp
    cap = pp.caption_for("blockstack", 7)
    assert "Episode #7" in cap and "Tomorrow: Light Snakes" in cap
    assert "3 TAY" in cap and "SOL" not in cap
    assert "Play Block Stack online today" in cap and "link in bio" in cap
    assert len(cap) < 2200
    assert pp.caption_for("lavaclimb", 1).count("Tomorrow: Block Stack") == 1
    tt = pp.tiktok_caption_for("blockstack", 7)
    assert "tinyurl.com/Arcade-Rivals" in tt and "link in bio" not in tt and len(tt) < 300


def test_parse_callback_only_own_chat():
    import party_post as pp
    def upd(chat, user, data):
        return {"callback_query": {"message": {"chat": {"id": chat}}, "from": {"id": user}, "data": data}}
    assert pp.parse_callback(upd(5, 5, "ok:ab"), "5", "ab") == "ok"
    assert pp.parse_callback(upd(5, 5, "new:ab"), "5", "ab") == "new"
    assert pp.parse_callback(upd(5, 6, "ok:ab"), "5", "ab") is None
    assert pp.parse_callback(upd(5, 5, "ok:zz"), "5", "ab") is None


def test_party_comment_replies():
    sys.path.insert(0, os.path.join(REPO, "scripts"))
    import ig_comment_replies as cr
    log = [{"episode": 3, "winner": "REX", "ranking": ["REX", "TAY", "LUMI", "NYX"]}]
    media = {"caption": "🎮 GAME 1 · Block Stack  |  Episode #3\n..."}
    assert cr.party_guess("4!") == 3 and cr.party_guess("Tay 🔥") == 2
    assert cr.party_guess("1 or 2") is None
    _, msg = cr.reply_party({"id": "a", "text": "4"}, media, log)
    assert "Rex" in msg
    _, msg = cr.reply_party({"id": "b", "text": "tay"}, media, log)
    assert "Tay" in msg and "2nd" in msg
    # People-Posts werden weiter wie bisher beantwortet
    action, msg = cr.reply_people({"id": "c", "text": "nice"}, {"caption": 'Person No. 0001 · "Ana"'})
    assert action == "reply" and "Episode" not in msg


def test_scheduler_switches_people_to_party():
    js_path = os.path.join(REPO, "cloudflare", "people_scheduler", "src", "index.js")
    js = open(js_path, encoding="utf-8").read()
    assert 'PARTY_WORKFLOW = "party_post.yml"' in js
    wf = open(os.path.join(REPO, ".github", "workflows", "party_post.yml"), encoding="utf-8").read()
    block = js.split("export const PARTY_MODES = {", 1)[1].split("};", 1)[0]
    modes = re.findall(r'"([^"]+)"', block)
    assert len(modes) == 2
    for mode in modes:
        assert f'- "{mode}"' in wf


def test_voices_for_every_reaction_word():
    from partykit import CHARACTERS, REACTIONS, voice
    words = {w for _, ws in REACTIONS.values() for w in ws} | {"WIN"}
    for c in CHARACTERS:
        for w in words:
            assert voice(c["key"], w) is not None, (c["key"], w)


def test_synth_song_renders_like_platform():
    import synth
    data = synth.songs()
    assert {"lobby", "sumoice"} <= set(data["songs"])
    x = synth.render("sumoice", 3.0)
    assert len(x) == 3 * synth.SR and 0.05 < abs(x).max() < 2


def test_cover_for_every_game():
    from cover import THEME, cover_frame
    from make_reel import GAMES, load
    from partykit import find_result
    for name in GAMES:
        game = load(name)
        assert game.NAME in THEME
        img = cover_frame(game, find_result(game, 0, 3, log=False), episode=12)
        assert img.size == (180, 320)


def test_daily_stats_zeigt_werbelinks():
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "party"))
    import daily_stats
    msg = daily_stats.message({"day": "2027-01-02", "title": "SUMO ICE", "players": 3, "fresh": 3,
                               "sources": {"ig-ad": 2, "tt-ad": 1}})
    assert "Instagram-Werbung 2" in msg and "TikTok-Werbung 1" in msg
