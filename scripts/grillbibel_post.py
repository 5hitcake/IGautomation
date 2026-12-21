"""Orchestriert den taeglichen Grillbibel-Content: waehlt je ein Rezept fuer
Karussell und Reel, rendert beides, schreibt next_carousel.json / next_reel.json
fuer publish.py und aktualisiert den Auswahl-State.

Nutzung:
  python grillbibel_post.py
"""
import json
import os
import subprocess

import grillbibel_caption as cap
import grillbibel_pick as pick
import grillbibel_reel as reel
import grillbibel_render as render

OUT_DIR = render.OUT_DIR
BRANCH = "grillbibel-media"


def make_review_thumb(video_path, out_path):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video_path, "-frames:v", "1",
                    "-q:v", "3", out_path], check=True)


def main():
    state = pick.load_state()
    recipes = pick.load_recipes()

    c_recipe, c_method = pick.pick_carousel_recipe(state, recipes)
    slide_paths = render.build_carousel(c_recipe["slug"], c_method.get("method"))
    rel_slides = [os.path.relpath(p, render.ROOT) for p in slide_paths]
    carousel_caption = cap.carousel_caption(c_recipe)
    next_carousel = {"type": "carousel", "files": rel_slides, "caption": carousel_caption,
                     "branch": "main"}
    with open(os.path.join(OUT_DIR, "next_carousel.json"), "w", encoding="utf-8") as f:
        json.dump(next_carousel, f, ensure_ascii=False, indent=2)

    r_recipe = pick.pick_reel_recipe(state, recipes)
    reel_path = reel.render_reel(r_recipe["slug"])
    rel_reel = os.path.relpath(reel_path, render.ROOT)
    reel_caption = cap.reel_caption(r_recipe)
    next_reel = {"type": "reel", "file": rel_reel, "caption": reel_caption, "branch": BRANCH}
    with open(os.path.join(OUT_DIR, "next_reel.json"), "w", encoding="utf-8") as f:
        json.dump(next_reel, f, ensure_ascii=False, indent=2)

    thumb_path = os.path.join(OUT_DIR, r_recipe["slug"], "reel_thumb.jpg")
    make_review_thumb(reel_path, thumb_path)

    with open(os.path.join(OUT_DIR, "next_carousel_caption.txt"), "w", encoding="utf-8") as f:
        f.write(carousel_caption)
    with open(os.path.join(OUT_DIR, "next_reel_caption.txt"), "w", encoding="utf-8") as f:
        f.write(reel_caption)

    pick.save_state(state)

    print(f"Karussell: {c_recipe['slug']} ({c_method.get('method')}) -> {rel_slides[0]}")
    print(f"Reel: {r_recipe['slug']} -> {rel_reel}")


if __name__ == "__main__":
    main()
