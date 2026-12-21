"""Waehlt taeglich ein Rezept fuer das Karussell und eins fuers Reel aus, ohne
nahe Wiederholungen - gleiches Prinzip wie common.pick_next_quote/pick_background,
aber eigener State (grillbibel_posted_log.json), analog zu kaufkraft_posted_log.json.
"""
import json
import os
import random

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
STATE_PATH = os.path.join(ROOT, "grillbibel_posted_log.json")
RECIPES_PATH = os.path.join(ROOT, "content", "grillbibel_recipes.json")


def load_state():
    if not os.path.exists(STATE_PATH):
        return {"posted_carousel_slugs": [], "posted_reel_slugs": []}
    with open(STATE_PATH, encoding="utf-8") as f:
        return json.load(f)


def save_state(state):
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def load_recipes():
    with open(RECIPES_PATH, encoding="utf-8") as f:
        return [r for r in json.load(f)["recipes"] if r.get("status", "live") == "live"]


def _cycle_pick(candidates, posted_key, state, all_slugs):
    posted = set(state.get(posted_key, []))
    unused = [r for r in candidates if r["slug"] not in posted]
    if not unused:
        # Zyklus fuer diese Kandidatenmenge neu starten
        posted -= {r["slug"] for r in candidates}
        state[posted_key] = list(posted)
        unused = candidates
    choice = random.choice(unused)
    state.setdefault(posted_key, []).append(choice["slug"])
    return choice


def pick_carousel_recipe(state, recipes=None):
    recipes = recipes if recipes is not None else load_recipes()
    recipe = _cycle_pick(recipes, "posted_carousel_slugs", state, recipes)
    method = random.choice(recipe["methods"])
    return recipe, method


def pick_reel_recipe(state, recipes=None):
    """Bevorzugt mehrmethodige Rezepte (interessantere Vergleichsgrafik), faellt
    auf alle Rezepte zurueck, wenn die mehrmethodigen gerade alle verbraucht sind."""
    recipes = recipes if recipes is not None else load_recipes()
    multi = [r for r in recipes if len(r["methods"]) > 1]
    pool = multi or recipes
    recipe = _cycle_pick(pool, "posted_reel_slugs", state, recipes)
    return recipe


if __name__ == "__main__":
    state = load_state()
    recipes = load_recipes()
    c_recipe, c_method = pick_carousel_recipe(state, recipes)
    r_recipe = pick_reel_recipe(state, recipes)
    print("Karussell:", c_recipe["slug"], c_method.get("method"))
    print("Reel:", r_recipe["slug"])
    save_state(state)
