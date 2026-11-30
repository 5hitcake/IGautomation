"""Einmal-/Wartungsskript: ordnet jedem Zitat in content/quotes_de.json ein
Hintergrund-Thema zu (galaxy/beach/city/garden/mountains/ocean/nature), passend
zur Bedeutung des Spruchs. Laeuft NICHT im Daily-Workflow - einfach erneut
ausfuehren, wenn neue Zitate ohne "theme"-Feld ergaenzt wurden.

Logik: Kategorie liefert einen sinnvollen Standard-Hintergrund, einzelne
Schluesselwoerter im Zitat-Text koennen das pro Zitat uebersteuern (z.B. "Sturm"
-> ocean, auch wenn die Kategorie sonst "mountains" waere)."""
import json
import os

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
QUOTES_PATH = os.path.join(ROOT, "content", "quotes_de.json")

CATEGORY_DEFAULT = {
    "Disziplin": "mountains",
    "Erfolg": "city",
    "Resilienz": "ocean",
    "Fokus": "nature",
    "Wachstum": "garden",
    "Mut": "mountains",
    "Gewohnheiten": "nature",
    "Selbstliebe": "beach",
    "Mindset": "galaxy",
}

# Reihenfolge zaehlt: erster Treffer gewinnt.
KEYWORD_OVERRIDES = [
    ("sturm", "ocean"),
    ("welle", "ocean"),
    ("meer", "ocean"),
    ("ozean", "ocean"),
    ("strand", "beach"),
    ("garten", "garden"),
    ("blüh", "garden"),
    ("wurzel", "garden"),
    ("berge", "mountains"),
    ("berg", "mountains"),
    ("gipfel", "mountains"),
    ("stadt", "city"),
    ("wald", "nature"),
    ("stern", "galaxy"),
    ("universum", "galaxy"),
]


def assign_theme(category, text):
    lowered = text.lower()
    for keyword, theme in KEYWORD_OVERRIDES:
        if keyword in lowered:
            return theme
    return CATEGORY_DEFAULT.get(category, "nature")


def main():
    with open(QUOTES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    counts = {}
    for quote in data["quotes"]:
        theme = assign_theme(quote["category"], quote["text"])
        quote["theme"] = theme
        counts[theme] = counts.get(theme, 0) + 1

    with open(QUOTES_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(f"{len(data['quotes'])} Zitate verarbeitet.")
    for theme, count in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"  {theme}: {count}")


if __name__ == "__main__":
    main()
