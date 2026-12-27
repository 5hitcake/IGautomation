"""Erzeugt ein komplettes Party-Reel fuer ein Minispiel.

python scripts/party/make_reel.py --game blockstack --out reel.mp4 [--winner 1-4] [--seed N]
python scripts/party/make_reel.py --day monday --out reel.mp4

Wochenplan: Mo Block Stack, Di Light Snakes, Mi Coin Maze, Do Quad Pong,
Fr Bomb Grid, Sa Sumo Ice, So Lava Climb.
Der Sieger wird fair ausgelost (jeder 25 %), wenn --winner fehlt.
"""
import argparse
import datetime
import json
import os
import random
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "games"))

from partykit import CHARACTERS, build_reel, find_result  # noqa: E402

GAMES = {
    "blockstack": ("blockstack", "BlockStack"),
    "snakes": ("snakes", "LightSnakes"),
    "coinmaze": ("coinmaze", "CoinMaze"),
    "quadpong": ("quadpong", "QuadPong"),
    "bombgrid": ("bombgrid", "BombGrid"),
    "sumoice": ("sumoice", "SumoIce"),
    "lavaclimb": ("lavaclimb", "LavaClimb"),
}
WEEK = ["blockstack", "snakes", "coinmaze", "quadpong", "bombgrid", "sumoice", "lavaclimb"]
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def load(name):
    mod, cls = GAMES[name]
    return getattr(__import__(mod), cls)()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", choices=list(GAMES))
    ap.add_argument("--day", choices=DAYS + ["today"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--winner", type=int, choices=[1, 2, 3, 4])
    ap.add_argument("--seed", type=int)
    ap.add_argument("--episode", type=int, help="Folgennummer fuers Titelbild")
    args = ap.parse_args()
    name = args.game
    if not name:
        day = args.day or "today"
        today = datetime.datetime.now(ZoneInfo("Europe/Berlin"))
        idx = today.weekday() if day == "today" else DAYS.index(day)
        name = WEEK[idx]
    game = load(name)
    sysrng = random.SystemRandom()
    winner = args.winner - 1 if args.winner else sysrng.randrange(4)
    seed0 = args.seed if args.seed is not None else sysrng.randrange(1, 10 ** 6)
    print(f"{game.NAME}: Sieger ausgelost -> {CHARACTERS[winner]['name']}")
    res = find_result(game, winner, seed0, log=False)
    n, total = build_reel(game, res, args.out)
    from cover import save_cover
    cover = save_cover(game, res, os.path.splitext(args.out)[0] + "_cover.jpg", args.episode)
    info = {"game": name, "title": game.NAME, "winner": CHARACTERS[res.winner]["name"],
            "ranking": [CHARACTERS[p]["name"] for p in res.ranking], "stats": res.stats,
            "seed": res.meta["seed"], "game_s": round(res.seconds, 1), "reel_s": round(total, 1),
            "cover": os.path.basename(cover)}
    print(json.dumps(info))
    with open(os.path.splitext(args.out)[0] + ".json", "w", encoding="utf-8") as fh:
        json.dump(info, fh, indent=2)


if __name__ == "__main__":
    main()
