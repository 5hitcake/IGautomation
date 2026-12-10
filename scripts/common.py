import json
import os
import random

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
STATE_PATH = os.path.join(ROOT, "posted_log.json")
QUOTES_PATH = os.path.join(ROOT, "content", "quotes_de.json")
HASHTAGS_PATH = os.path.join(ROOT, "content", "hashtags.json")
BACKGROUNDS_DIR = os.path.join(ROOT, "assets", "backgrounds")
BG_VIDEOS_DIR = os.path.join(ROOT, "assets", "bg_videos")
MUSIC_DIR = os.path.join(ROOT, "assets", "music")
GENERATED_DIR = os.path.join(ROOT, "assets", "generated")
FONTS_DIR = os.path.join(ROOT, "assets", "fonts")

RECENT_BACKGROUND_WINDOW = 5

# Hintergrund-Themen fuer die Reels - assets/backgrounds/<theme>/ und
# assets/bg_videos/<theme>/ halten die passenden Bilder/Clips. "_unused" wird
# nie automatisch ausgewaehlt.
THEMES = ["galaxy", "beach", "city", "garden", "mountains", "ocean", "nature"]


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_state():
    if not os.path.exists(STATE_PATH):
        return {"posted_quote_ids": [], "recent_assets": {}}
    return load_json(STATE_PATH)


def save_state(state):
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def pick_next_quote(state):
    quotes = load_json(QUOTES_PATH)["quotes"]
    posted = set(state.get("posted_quote_ids", []))
    unused = [q for q in quotes if q["id"] not in posted]
    if not unused:
        # Alle zitate wurden gezeigt -> naechster Aufruf resettet den Zyklus statt zu crashen
        state["posted_quote_ids"] = []
        unused = quotes
    quote = random.choice(unused)
    state.setdefault("posted_quote_ids", []).append(quote["id"])
    return quote


def _theme_assets(theme):
    """Liste von (pfad, ist_video) fuer ein Thema: Videos (echte Bewegung)
    zuerst, dann Standbilder."""
    assets = []
    video_dir = os.path.join(BG_VIDEOS_DIR, theme)
    if os.path.isdir(video_dir):
        assets += [
            (os.path.join(video_dir, f), True)
            for f in sorted(os.listdir(video_dir))
            if f.lower().endswith((".mp4", ".mov"))
        ]
    image_dir = os.path.join(BACKGROUNDS_DIR, theme)
    if os.path.isdir(image_dir):
        assets += [
            (os.path.join(image_dir, f), False)
            for f in sorted(os.listdir(image_dir))
            if f.lower().endswith((".png", ".jpg", ".jpeg"))
        ]
    return assets


def pick_theme_asset(state, theme):
    """Waehlt ein Hintergrund-Asset (Video oder Bild) passend zum Thema des
    Zitats, vermeidet kuerzlich benutzte. Ist das Thema (noch) leer - z.B.
    bevor KI-Hintergruende dafuer generiert wurden - wird auf irgendein
    anderes Thema ausgewichen, damit nie ohne Hintergrund gepostet wird.
    Gibt (pfad, ist_video) zurueck."""
    assets = _theme_assets(theme)
    fallback_theme = theme
    if not assets:
        for other in THEMES:
            assets = _theme_assets(other)
            if assets:
                fallback_theme = other
                break
    if not assets:
        raise RuntimeError("Kein Hintergrund-Asset in assets/backgrounds oder assets/bg_videos gefunden.")

    recent = state.setdefault("recent_assets", {}).setdefault(fallback_theme, [])
    candidates = [(p, v) for p, v in assets if os.path.basename(p) not in recent] or assets
    choice_path, is_video = random.choice(candidates)
    recent.append(os.path.basename(choice_path))
    state["recent_assets"][fallback_theme] = recent[-RECENT_BACKGROUND_WINDOW:]
    return choice_path, is_video


def pick_music():
    """Gibt einen zufaelligen Musiktrack aus assets/music zurueck, oder None
    wenn der Ordner (noch) leer ist - dann wird das Reel stumm erstellt."""
    if not os.path.isdir(MUSIC_DIR):
        return None
    supported = (".mp3", ".wav", ".m4a", ".aac")
    files = [f for f in os.listdir(MUSIC_DIR) if f.lower().endswith(supported)]
    if not files:
        return None
    return os.path.join(MUSIC_DIR, random.choice(files))


SUPPORT_PATH = os.path.join(ROOT, "content", "support.json")


def support_line(key):
    """Kurzer Unterstützungs-Hinweis (Ko-fi-Link steht in der Bio). Leer, wenn nicht konfiguriert."""
    try:
        with open(SUPPORT_PATH, encoding="utf-8") as f:
            return (json.load(f).get("lines", {}).get(key) or "").strip()
    except (OSError, ValueError):
        return ""


def build_caption(quote_text, category):
    hashtag_data = load_json(HASHTAGS_PATH)
    category_tags = hashtag_data["by_category"].get(category, [])
    general_tags = hashtag_data["general"]

    # Instagram erlaubt seit Dez. 2025 hoechstens 5 Hashtags pro Post.
    chosen_category = random.sample(category_tags, min(2, len(category_tags)))
    chosen_general = random.sample(general_tags, min(3, len(general_tags)))
    tags = chosen_category + chosen_general
    random.shuffle(tags)

    support = support_line("quotes")
    support = f"\n\n{support}" if support else ""
    return f"{quote_text}{support}\n\n•\n\n{' '.join(tags)}"
