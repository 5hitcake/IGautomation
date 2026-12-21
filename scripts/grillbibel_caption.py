"""Erzeugt Captions + Hashtags fuer @grillbibel (Karussell und Reel).

Rein regelbasiert (Templates + Zufallsauswahl), wie der Rest der Pipeline -
kein LLM-Aufruf noetig, damit das Posten auch ohne externe Abhaengigkeit laeuft.
"""
import random

BASE_TAGS = ["#grillbibel", "#bbq", "#grillen", "#grillrezepte", "#grillliebe",
             "#foodporn", "#homemadefood", "#bbqlovers", "#grillsaison"]

ANIMAL_TAGS = {
    "schwein": ["#pulledpork", "#schweinefleisch", "#porkbelly"],
    "rind": ["#steak", "#beef", "#rindfleisch"],
    "huhn": ["#chicken", "#haehnchen", "#poultry"],
    "fisch": ["#fisch", "#seafood", "#lachs"],
    "vegetarisch": ["#vegetarisch", "#veggiegrill", "#meatfree"],
}

METHOD_TAGS = {
    "gas": ["#gasgrill"],
    "kohle": ["#holzkohlegrill", "#kohlegrill"],
    "dutch": ["#dutchoven"],
}

HOOKS_CAROUSEL = [
    "{name} — Schritt für Schritt zum perfekten Ergebnis. 👉 Swipe für das ganze Rezept.",
    "So wird {name} wirklich gut. Alle Schritte im Swipe-Karussell. 👉",
    "{name} vom Grill — einmal durchswipen und nachkochen. 🔥",
    "Rezept-Karte: {name}. Zutaten, Schritte, fertig. Swipe durch ➡️",
]

HOOKS_REEL = [
    "{name}: Gas, Kohle oder Dutch Oven — welche Methode passt zu dir?",
    "{n_methods} Methoden, ein Rezept: {name} im Vergleich.",
    "So unterschiedlich dauert {name} je nach Grillmethode. 🔥",
    "{name} — und das sind die Unterschiede zwischen den Methoden.",
]

CTA_LINES = [
    "Vollständiges Rezept mit allen Mengen & Zeiten auf grillbibel.de (Link in der Bio).",
    "Das komplette Rezept inkl. aller Varianten gibt's auf grillbibel.de — Link in der Bio.",
    "Alle Details, Zutaten & Tipps: grillbibel.de (Link in der Bio).",
]

SUBMIT_LINES = [
    "Du hast ein Rezept, das in die Grillbibel gehört? Einreichen über den Link in der Bio.",
    "Eigenes Rezept für die Grillbibel? Reich es über den Link in der Bio ein.",
]


def hashtags(recipe, extra_n=6):
    tags = list(BASE_TAGS)
    tags += ANIMAL_TAGS.get(recipe.get("animal", ""), [])
    for m in recipe.get("methods_available", []):
        tags += METHOD_TAGS.get(m, [])
    # dedupe, feste Reihenfolge
    seen, out = set(), []
    for t in tags:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out[:extra_n + len(BASE_TAGS)]


def carousel_caption(recipe, rng=None):
    rng = rng or random
    hook = rng.choice(HOOKS_CAROUSEL).format(name=recipe["name"])
    cta = rng.choice(CTA_LINES)
    submit = rng.choice(SUBMIT_LINES)
    tags = " ".join(hashtags(recipe))
    return f"{hook}\n\n{recipe['description']}\n\n{cta}\n{submit}\n\n{tags}"


def reel_caption(recipe, rng=None):
    rng = rng or random
    n_methods = len(recipe.get("methods_available", [])) or 1
    hook = rng.choice(HOOKS_REEL).format(name=recipe["name"], n_methods=n_methods)
    cta = rng.choice(CTA_LINES)
    tags = " ".join(hashtags(recipe))
    return f"{hook}\n\n{cta}\n\n{tags}"


if __name__ == "__main__":
    import json
    import sys

    with open("content/grillbibel_recipes.json", encoding="utf-8") as f:
        recs = {r["slug"]: r for r in json.load(f)["recipes"]}
    r = recs[sys.argv[1] if len(sys.argv) > 1 else "pulledpork"]
    print("--- Karussell ---")
    print(carousel_caption(r))
    print("\n--- Reel ---")
    print(reel_caption(r))
