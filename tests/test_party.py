"""Party-Reels: jedes Minispiel simuliert vollstaendig und liefert eine gueltige Rangliste."""
import os
import sys

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..", "scripts", "party")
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
