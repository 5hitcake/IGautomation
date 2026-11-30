"""Baut aus dem fertigen Story-Reel einen kurzen Story-Teaser und schreibt next_story.json.

Instagram-Stories bekommen per API keine Link-Sticker. Der Teaser zeigt deshalb die ersten
Sekunden des Reels (Hook + Anfang der Geschichte) mit einem Hinweis-Banner, dass die ganze
Geschichte als neues Reel im Profil steht. Wer neugierig ist, tippt aufs Profil.

Nutzung (im Workflow, nach make_reel):
  python scripts/story_teaser.py --account horror
Ergebnis: assets/story_reels/<account>/story_<id>.mp4 + next_story.json (Typ "story" fuer publish.py)
"""

import argparse
import json
import os
import subprocess

import story_reel as sr

TEASER_SECONDS = 15
FADE_SECONDS = 1.0
BANNER_TOP = 1540  # unterhalb der Reel-Texte, oberhalb der Instagram-Bedienelemente
BANNER_H = 190
KICKER = "NEUES REEL"
LINE = "Die ganze Geschichte jetzt im Profil"


def _escape(text):
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def teaser_filter(accent, duration):
    """ffmpeg-Filter: Banner unten, Video und Ton am Ende ausblenden."""
    color = "0x{:02x}{:02x}{:02x}".format(*accent)
    bold = os.path.join(sr.FONTS, "Poppins-Bold.ttf")
    semi = os.path.join(sr.FONTS, "Poppins-SemiBold.ttf")
    fade_start = max(0.0, duration - FADE_SECONDS)
    video = (
        f"drawbox=x=0:y={BANNER_TOP}:w=iw:h={BANNER_H}:color=black@0.62:t=fill,"
        f"drawbox=x=0:y={BANNER_TOP}:w=iw:h=6:color={color}@1:t=fill,"
        f"drawtext=fontfile='{_escape(bold)}':text='{_escape(KICKER)}':fontcolor={color}:fontsize=46:"
        f"x=(w-text_w)/2:y={BANNER_TOP + 34},"
        f"drawtext=fontfile='{_escape(semi)}':text='{_escape(LINE)}':fontcolor=white:fontsize=50:"
        f"x=(w-text_w)/2:y={BANNER_TOP + 100},"
        f"fade=t=out:st={fade_start:.2f}:d={FADE_SECONDS}"
    )
    audio = f"afade=t=out:st={fade_start:.2f}:d={FADE_SECONDS}"
    return video, audio


def make_teaser(account, seconds=TEASER_SECONDS):
    cfg, _ = sr.load_account(account)
    out_dir = os.path.join(sr.OUT_ROOT, account)
    with open(os.path.join(out_dir, "next_post.json"), "r", encoding="utf-8") as f:
        post = json.load(f)
    reel = os.path.join(out_dir, post["file"])
    duration = min(float(seconds), float(post.get("duration") or seconds))
    filename = f"story_{post['story_id']}.mp4"
    video_filter, audio_filter = teaser_filter(cfg["accent"], duration)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error", "-i", reel, "-t", f"{duration:.2f}",
        "-vf", video_filter, "-af", audio_filter,
        "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
        os.path.join(out_dir, filename),
    ]  # fmt: skip
    subprocess.run(cmd, check=True)
    story = {
        "type": "story",
        "file": filename,
        "branch": post["branch"],
        "account": account,
        "story_id": post["story_id"],
    }
    with open(os.path.join(out_dir, "next_story.json"), "w", encoding="utf-8") as f:
        json.dump(story, f, ensure_ascii=False, indent=2)
    print(f"Story-Teaser fertig: {filename} ({duration:.0f} s)")
    return os.path.join(out_dir, filename), story


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--account", choices=sr.ACCOUNTS, required=True)
    args = parser.parse_args()
    make_teaser(args.account)


if __name__ == "__main__":
    main()
