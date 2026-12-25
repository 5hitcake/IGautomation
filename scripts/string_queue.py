"""Raetsel-Ablauf fuer @stringart.daily ("Quiz des Tages"):
  mittags (11:07 UTC)  neues Reel direkt posten (direct, normale Caption)
  abends  (17:07 UTC)  Reel vom Vorabend aufloesen (reveal), neues fuer morgen Abend einreihen (enqueue)
                       und gleich als Raetsel-Story zeigen (teaser) - 24 h vor seiner Aufloesung
Nur ein Reel mit Raetsel-Story bekommt die Aufloesungs-Caption ("Did you guess it?").

  python scripts/string_queue.py direct  assets/string_art/out   (mittags / von Hand)

  python scripts/string_queue.py teaser  assets/string_art/out   (abends, nach enqueue)


Jeder Lauf (string_art.yml):
  1. reveal   Liegt ein Reel in der Warteschlange (assets/string_art/queue/queued.json, Video auf dem
              Branch string-art-queue), wird es jetzt als Aufloesung gepostet ("Did you guess it? ...").
  2. enqueue  Das gerade erstellte und freigegebene Reel kommt in die Warteschlange; aus dem Video
              wird ein Standbild mitten im Entstehen geschnitten und als Raetsel-Story gepostet
              ("Who is it? Answer in my next reel").
Beim allerersten Lauf ist die Warteschlange leer: dann gibt es nur die Raetsel-Story.

  python scripts/string_queue.py reveal  assets/string_art/out
  python scripts/string_queue.py enqueue assets/string_art/out
  python scripts/string_queue.py clear   assets/string_art/out   (abends nur Aufloesung, nichts Neues)
"""
import argparse
import json
import os
import re
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
QUEUE_DIR = os.path.join(ROOT, "assets", "string_art", "queue")
QUEUED = os.path.join(QUEUE_DIR, "queued.json")
FONTS = os.path.join(ROOT, "assets", "fonts")
MEDIA_BRANCH = "string-art-media"
W, H = 1080, 1920
HOLD_SECONDS = 5.0    # so lange steht das fertige Bild am Ende (string_art.render)
THREAD_SECONDS = 18.0
# Anteil der Faden-Phase im Raetsel-Bild. 0.88 war zu deutlich (Wolverine 11.12. sofort erkennbar);
# bei ~0.62 sind nur Silhouette und grobe Schatten zu sehen, Augen/Mund noch nicht.
TEASER_PROGRESS = 0.62


def font(weight, size):
    return ImageFont.truetype(os.path.join(FONTS, f"Poppins-{weight}.ttf"), size)


def write_output(**kv):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as f:
            f.writelines(f"{k}={v}\n" for k, v in kv.items())
    print(kv)


def reveal_caption(post):
    """Erste Zeile der normalen Caption durch die Aufloesung ersetzen - nur wenn es zu diesem Reel
    wirklich eine Raetsel-Story gab (teased)."""
    title = post.get("title") or "it"
    if post.get("kind") == "illusion" or not post.get("teased"):
        return post.get("caption", "")
    hook = f"Did you guess it? It's {title}! 🎯"
    rest = post.get("caption", "").split("\n", 1)
    body = rest[1].lstrip("\n") if len(rest) > 1 else ""
    return f"{hook}\n\n{body}" if body else hook


def teaser_time(seconds):
    """Zeitpunkt im Video, an dem das Bild zu ~TEASER_PROGRESS entstanden ist."""
    thread_end = seconds - HOLD_SECONDS
    return max(1.0, thread_end - THREAD_SECONDS * (1 - TEASER_PROGRESS))


def video_seconds(video):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                          video], capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def grab_frame(video, t, path):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1",
                    path], check=True)
    return path


def build_teaser(frame_path, kind, out_path):
    """Story 1080x1920: halb fertiges Fadenbild + Frage oben + Hinweis unten."""
    img = Image.open(frame_path).convert("RGB").resize((W, H), Image.LANCZOS)
    d = ImageDraw.Draw(img, "RGBA")
    # dunkle Verlaeufe oben und unten, damit der Text auf jedem Holz lesbar ist
    grad = Image.new("L", (1, 420))
    for y in range(420):
        grad.putpixel((0, y), int(200 * (1 - y / 420) ** 1.4))
    top = grad.resize((W, 420))
    img.paste(Image.new("RGB", (W, 420), (0, 0, 0)), (0, 0), top)
    img.paste(Image.new("RGB", (W, 420), (0, 0, 0)), (0, H - 420), top.transpose(Image.FLIP_TOP_BOTTOM))
    d = ImageDraw.Draw(img)
    question = "WHO IS IT?"
    d.text((W / 2, 230), question, font=font("Bold", 96), fill=(255, 255, 255), anchor="mm")
    d.text((W / 2, 330), "Guess now - reply to this story", font=font("Regular", 42),
           fill=(235, 235, 235), anchor="mm")
    d.text((W / 2, H - 300), "The answer comes tomorrow evening", font=font("SemiBold", 46),
           fill=(255, 255, 255), anchor="mm")
    d.text((W / 2, H - 230), "@stringart.daily", font=font("Regular", 38), fill=(255, 214, 120), anchor="mm")
    img.save(out_path, "JPEG", quality=90)
    return out_path


def cmd_reveal(out_dir):
    if not os.path.exists(QUEUED):
        write_output(reveal="false")
        return
    with open(QUEUED, encoding="utf-8") as f:
        post = json.load(f)
    video = os.path.join(out_dir, post["file"])
    if not os.path.exists(video):
        print(f"Video der Warteschlange fehlt: {video}")
        write_output(reveal="false")
        return
    reveal = {k: post[k] for k in ("file", "thumb_offset", "motif", "kind", "title") if k in post}
    reveal.update({"type": "reel", "branch": MEDIA_BRANCH, "caption": reveal_caption(post)})
    with open(os.path.join(out_dir, "reveal_post.json"), "w", encoding="utf-8") as f:
        json.dump(reveal, f, ensure_ascii=False, indent=2)
    write_output(reveal="true", reveal_video=post["file"], reveal_motif=post.get("motif", ""))


def cmd_direct(out_dir):
    """Neues Reel sofort posten (ohne Warteschlange, normale Caption)."""
    with open(os.path.join(out_dir, "next_post.json"), encoding="utf-8") as f:
        post = json.load(f)
    post = {k: v for k, v in post.items() if k != "teased"}
    post.update({"type": "reel", "branch": MEDIA_BRANCH})
    with open(os.path.join(out_dir, "reveal_post.json"), "w", encoding="utf-8") as f:
        json.dump(post, f, ensure_ascii=False, indent=2)
    write_output(reveal="true", reveal_video=post["file"], reveal_motif=post.get("motif", ""),
                 queued_video="", teaser="")


def cmd_enqueue(out_dir):
    """Neues Reel in die Warteschlange (Raetsel-Story danach per cmd_teaser)."""
    with open(os.path.join(out_dir, "next_post.json"), encoding="utf-8") as f:
        post = json.load(f)
    post.pop("teased", None)
    story = os.path.join(out_dir, "teaser_story.json")
    if os.path.exists(story):
        os.remove(story)
    os.makedirs(QUEUE_DIR, exist_ok=True)
    with open(QUEUED, "w", encoding="utf-8") as f:
        json.dump(post, f, ensure_ascii=False, indent=2)
    write_output(queued_video=post["file"])


def cmd_teaser(out_dir):
    """Abends nach enqueue: Raetsel-Story zum eingereihten Reel bauen (nicht fuer Muster), 'teased'
    markieren, damit die Aufloesung die Raetsel-Caption bekommt."""
    if not os.path.exists(QUEUED):
        write_output(teaser="")
        return
    with open(QUEUED, encoding="utf-8") as f:
        post = json.load(f)
    video = os.path.join(out_dir, post["file"])
    if post.get("kind") == "illusion" or post.get("teased") or not os.path.exists(video):
        print("Keine Raetsel-Story (Muster, schon gezeigt oder Video fehlt).")
        write_output(teaser="")
        return
    stem = re.sub(r"\.mp4$", "", post["file"])
    frame = grab_frame(video, teaser_time(video_seconds(video)), os.path.join(out_dir, f".{stem}_frame.png"))
    teaser = f"teaser_{stem}.jpg"
    build_teaser(frame, post.get("kind"), os.path.join(out_dir, teaser))
    with open(os.path.join(out_dir, "teaser_story.json"), "w", encoding="utf-8") as f:
        json.dump({"type": "story", "file": teaser, "branch": MEDIA_BRANCH}, f, indent=2)
    post["teased"] = True
    with open(QUEUED, "w", encoding="utf-8") as f:
        json.dump(post, f, ensure_ascii=False, indent=2)
    write_output(teaser=teaser)


def cmd_clear(out_dir):
    """Nach einer Aufloesung ohne neues Reel: Warteschlange leeren, sonst kaeme dasselbe Reel
    morgen Abend noch einmal."""
    if os.path.exists(QUEUED):
        os.remove(QUEUED)
    write_output(queued_video="", teaser="")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["reveal", "enqueue", "teaser", "direct", "clear"])
    ap.add_argument("out_dir")
    args = ap.parse_args(argv)
    {"reveal": cmd_reveal, "enqueue": cmd_enqueue, "teaser": cmd_teaser,
     "direct": cmd_direct, "clear": cmd_clear}[args.command](args.out_dir)


if __name__ == "__main__":
    sys.exit(main())
