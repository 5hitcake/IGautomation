#!/usr/bin/env python3
"""Extract structured recipe data from the Grillbibel index.html into JSON,
so the Instagram-automation scripts have a clean data source instead of
parsing the live HTML themselves."""
import json
import re
import sys

from bs4 import BeautifulSoup

SRC = "/home/user/grillbibel/index.html"
OUT = "/home/user/IGautomation/content/grillbibel_recipes.json"


def text_of(el):
    if el is None:
        return None
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()


def parse_meta_bar(panel):
    meta = {}
    bar = panel.find("div", class_="meta-bar", recursive=False) or panel.find("div", class_="meta-bar")
    if not bar:
        return meta
    for item in bar.find_all("div", class_="meta-item"):
        label = text_of(item.find("p", class_="meta-label"))
        value = text_of(item.find("p", class_="meta-value"))
        if label:
            meta[label] = value
    return meta


def parse_list(panel, cls_match):
    ul = panel.find("ul", class_=cls_match)
    if not ul:
        return []
    return [text_of(li) for li in ul.find_all("li", recursive=False)]


def parse_steps(panel):
    steps = []
    ol = panel.find("ol", class_="steps")
    if not ol:
        return steps
    for li in ol.find_all("li", recursive=False):
        title = text_of(li.find("p", class_="step-title"))
        body = text_of(li.find("div", class_="step-body"))
        if title or body:
            steps.append({"title": title, "body": body})
    return steps


def parse_panel_content(panel):
    hero = panel.find("img", class_="hero-img")
    return {
        "image": hero["src"] if hero and hero.has_attr("src") else None,
        "meta": parse_meta_bar(panel),
        "ingredients": parse_list(panel, re.compile(r"^plain$")),
        "steps": parse_steps(panel),
    }


def main():
    with open(SRC, "r", encoding="utf-8") as f:
        soup = BeautifulSoup(f.read(), "lxml")

    # pull the `recipes` JS array for canonical metadata (name/animal/methods/duration/difficulty/image/page)
    script_text = ""
    for s in soup.find_all("script"):
        if s.string and "var recipes = [" in s.string:
            script_text = s.string
            break
    m = re.search(r"var recipes = (\[.*?\]);", script_text, re.S)
    recipes_js_raw = m.group(1) if m else "[]"

    def js_obj_to_json(raw):
        raw = re.sub(r"(\w+):", r'"\1":', raw)
        raw = re.sub(r",(\s*[\]}])", r"\1", raw)
        return raw

    try:
        recipes_meta = json.loads(js_obj_to_json(recipes_js_raw))
    except Exception as e:
        print("WARN: could not parse recipes[] JS array:", e, file=sys.stderr)
        recipes_meta = []

    out = []
    for rm in recipes_meta:
        page_id = rm.get("page")
        slug = page_id.replace("page-", "") if page_id else None
        page_div = soup.find("div", id=page_id) if page_id else None
        if not page_div:
            out.append({**rm, "slug": slug, "found": False})
            continue

        eyebrow = text_of(page_div.find("p", class_="recipe-eyebrow"))
        title = text_of(page_div.find("h1", class_="recipe-title-h1"))
        dek = text_of(page_div.find("p", class_="recipe-dek"))
        recipe_page = page_div.find("div", class_="recipe-page")

        methods_out = []
        if recipe_page:
            method_panels = recipe_page.find_all("div", class_="method-panel", recursive=False)
            if method_panels:
                for mp in method_panels:
                    method_key = mp.get("data-method")
                    data = parse_panel_content(mp)
                    data["method"] = method_key
                    methods_out.append(data)
            else:
                data = parse_panel_content(recipe_page)
                data["method"] = None
                methods_out.append(data)

        out.append({
            "slug": slug,
            "page_id": page_id,
            "name": rm.get("name"),
            "animal": rm.get("animal"),
            "animal_label": rm.get("animalLabel"),
            "methods_available": rm.get("methods"),
            "duration": rm.get("duration"),
            "duration_label": rm.get("durationLabel"),
            "difficulty": rm.get("difficulty"),
            "difficulty_label": rm.get("difficultyLabel"),
            "status": rm.get("status"),
            "card_image": rm.get("image"),
            "eyebrow": eyebrow,
            "title": title,
            "description": dek,
            "methods": methods_out,
        })

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"recipes": out}, f, ensure_ascii=False, indent=2)

    live = [r for r in out if r.get("status") == "live"]
    print(f"Extracted {len(out)} recipes ({len(live)} live) -> {OUT}")
    missing = [r["slug"] for r in out if not r.get("methods")]
    if missing:
        print("WARN: no content parsed for:", missing, file=sys.stderr)


if __name__ == "__main__":
    main()
