"""Rendert ein dunkles, animiertes Reel (1080x1920) fuer @mindset_und.motivation:
ein zum Zitat thematisch passender Hintergrund (Themen-Video mit echter Bewegung,
sonst ein sanft heranzoomendes Themen-Bild), dunkel abgetoent + Vignette, darueber
der Zitat-Text zeilenweise kaskadierend eingeblendet, dazu optional ruhige Musik
aus assets/music. Schreibt assets/generated/next_post.json fuer publish.py.
Benoetigt ffmpeg."""
import json
import os
import shutil
import subprocess
import tempfile

from common import (
    FONTS_DIR,
    GENERATED_DIR,
    ROOT,
    build_caption,
    load_state,
    pick_music,
    pick_next_quote,
    pick_theme_asset,
    save_state,
)
from PIL import Image, ImageDraw, ImageFont

CANVAS_SIZE = (1080, 1920)
HANDLE = "@mindset_und.motivation"
MUSIC_VOLUME = 0.22  # 0-1, gedaempft - die Musik soll ruhig im Hintergrund bleiben
FPS = 25
FADE_SECONDS = 0.6
STAGGER_SECONDS = 0.3
MAX_FONT_SIZE = 76
MIN_FONT_SIZE = 44
MAX_TEXT_WIDTH_RATIO = 0.85
MAX_TEXT_HEIGHT_RATIO = 0.42
UPSCALE_FACTOR = 2  # Spielraum fuer den Zoom, ohne dass das Bild weich/pixelig wird


def check_ffmpeg():
    if not shutil.which("ffmpeg"):
        raise SystemExit(
            "ffmpeg wurde nicht gefunden. Lokal installieren z.B. via "
            "'winget install Gyan.FFmpeg' (danach Terminal neu starten). "
            "Auf GitHub Actions wird es im daily_post.yml Workflow automatisch installiert."
        )


def reading_duration(text):
    words = len(text.split())
    return max(7.0, min(15.0, words / 2.0 + 4.0))


def wrap_text(text, font, max_width):
    dummy_draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    words = text.split()
    lines, current = [], ""
    for word in words:
        trial = f"{current} {word}".strip()
        if dummy_draw.textlength(trial, font=font) <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def fit_font_and_lines(text, max_width, max_height):
    size = MAX_FONT_SIZE
    while size >= MIN_FONT_SIZE:
        font = ImageFont.truetype(os.path.join(FONTS_DIR, "Poppins-Bold.ttf"), size)
        lines = wrap_text(text, font, max_width)
        line_height = int(size * 1.35)
        if line_height * len(lines) <= max_height:
            return font, lines, line_height
        size -= 4
    font = ImageFont.truetype(os.path.join(FONTS_DIR, "Poppins-Bold.ttf"), MIN_FONT_SIZE)
    lines = wrap_text(text, font, max_width)
    return font, lines, int(MIN_FONT_SIZE * 1.35)


def ffmpeg_escape(value):
    """Escaped einen Wert fuer die Verwendung innerhalb eines ffmpeg-Filterausdrucks
    (Doppelpunkt trennt Filter-Optionen, Backslash/Anführungszeichen sind Sonderzeichen)."""
    return value.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def build_text_and_box_filters(lines, font_size, line_height, tmp_dir):
    """Baut pro Zeile einen drawtext-Filter mit kaskadierendem Fade-/Hochgleit-
    Einblenden ("Bewegung im Text") plus eine dunkle, halbtransparente Box
    dahinter fuer Lesbarkeit (dunkles Design)."""
    total_height = line_height * len(lines)
    start_y = (CANVAS_SIZE[1] - total_height) // 2
    font_path = ffmpeg_escape(os.path.join(FONTS_DIR, "Poppins-Bold.ttf"))

    box_top = start_y - 55
    box_bottom = start_y + total_height + 55
    filters = [
        # Ganzflaechige dunkle Abtoenung fuer das dunkle Design (zusaetzlich zu eq/vignette
        # im Hintergrund-Filter), dahinter nochmal dunkler fuer die Textlesbarkeit.
        f"drawbox=x=0:y=0:w={CANVAS_SIZE[0]}:h={CANVAS_SIZE[1]}:color=black@0.38:t=fill",
        f"drawbox=x=0:y={box_top}:w={CANVAS_SIZE[0]}:h={box_bottom - box_top}:color=black@0.42:t=fill",
    ]

    for i, line in enumerate(lines):
        textfile_path = os.path.join(tmp_dir, f"line_{i}.txt")
        with open(textfile_path, "w", encoding="utf-8") as f:
            f.write(line)
        y = start_y + i * line_height + int(line_height * 0.15)
        start = round(i * STAGGER_SECONDS, 2)
        end = round(start + FADE_SECONDS, 2)
        alpha_expr = f"if(lt(t\\,{start})\\,0\\,if(lt(t\\,{end})\\,(t-{start})/{FADE_SECONDS}\\,1))"
        y_expr = f"{y}+24*(1-min(1\\,max(0\\,(t-{start})/{FADE_SECONDS})))"
        filters.append(
            "drawtext="
            f"textfile={ffmpeg_escape(textfile_path)}:"
            f"fontfile={font_path}:"
            f"fontsize={font_size}:fontcolor=white:"
            "shadowcolor=black@0.7:shadowx=2:shadowy=2:"
            "x=(w-text_w)/2:"
            f"y='{y_expr}':alpha='{alpha_expr}'"
        )

    handle_font_size = 32
    handle_y = box_bottom + 36
    handle_start = round(len(lines) * STAGGER_SECONDS, 2)
    handle_alpha = f"if(lt(t\\,{handle_start})\\,0\\,min(1\\,(t-{handle_start})/{FADE_SECONDS}))"
    filters.append(
        "drawtext="
        f"text={ffmpeg_escape(HANDLE)}:"
        f"fontfile={ffmpeg_escape(os.path.join(FONTS_DIR, 'Poppins-Regular.ttf'))}:"
        f"fontsize={handle_font_size}:fontcolor=white@0.85:"
        f"x=(w-text_w)/2:y={handle_y}:alpha='{handle_alpha}'"
    )
    return filters


def render_video(bg_path, is_video, text_filters, music_path, output_path, duration):
    w, h = CANVAS_SIZE
    cover_w, cover_h = w * UPSCALE_FACTOR, h * UPSCALE_FACTOR

    if is_video:
        bg_filters = (
            f"scale={cover_w}:{cover_h}:force_original_aspect_ratio=increase,"
            f"crop={cover_w}:{cover_h},scale={w}:{h},"
            "eq=brightness=-0.18:saturation=0.72,vignette"
        )
        base_cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", bg_path]
    else:
        frames = max(1, int(duration * FPS))
        bg_filters = (
            f"scale={cover_w}:{cover_h}:force_original_aspect_ratio=increase,"
            f"crop={cover_w}:{cover_h},"
            f"zoompan=z='min(zoom+0.0007,1.18)':d={frames}:"
            "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"s={w}x{h}:fps={FPS},"
            "eq=brightness=-0.18:saturation=0.72,vignette"
        )
        base_cmd = ["ffmpeg", "-y", "-loop", "1", "-framerate", str(FPS), "-i", bg_path]

    video_chain = ",".join([bg_filters] + text_filters)

    if music_path:
        cmd = base_cmd + ["-stream_loop", "-1", "-i", music_path]
        filter_complex = f"[0:v]{video_chain}[v];[2:a]volume={MUSIC_VOLUME}[a]"
        cmd += [
            "-filter_complex", filter_complex,
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-t", str(duration),
            "-movflags", "+faststart",
            output_path,
        ]
    else:
        filter_complex = f"[0:v]{video_chain}[v]"
        cmd = base_cmd + [
            "-filter_complex", filter_complex,
            "-map", "[v]",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-t", str(duration),
            "-movflags", "+faststart",
            output_path,
        ]
    subprocess.run(cmd, check=True)


def main():
    check_ffmpeg()
    os.makedirs(GENERATED_DIR, exist_ok=True)
    state = load_state()
    quote = pick_next_quote(state)
    bg_path, is_video = pick_theme_asset(state, quote.get("theme", "nature"))
    music_path = pick_music()
    duration = reading_duration(quote["text"])

    max_width = int(CANVAS_SIZE[0] * MAX_TEXT_WIDTH_RATIO)
    max_height = int(CANVAS_SIZE[1] * MAX_TEXT_HEIGHT_RATIO)
    font, lines, line_height = fit_font_and_lines(quote["text"], max_width, max_height)

    with tempfile.TemporaryDirectory(dir=GENERATED_DIR) as tmp_dir:
        text_filters = build_text_and_box_filters(lines, font.size, line_height, tmp_dir)
        output_path = os.path.join(GENERATED_DIR, f"quote_{quote['id']:04d}.mp4")
        render_video(bg_path, is_video, text_filters, music_path, output_path, duration)

    caption = build_caption(quote["text"], quote["category"])
    relative_path = os.path.relpath(output_path, ROOT).replace("\\", "/")
    next_post = {"type": "reel", "file": relative_path, "caption": caption}
    with open(os.path.join(GENERATED_DIR, "next_post.json"), "w", encoding="utf-8") as f:
        json.dump(next_post, f, ensure_ascii=False, indent=2)

    # Dasselbe Reel zusaetzlich automatisch als Story teilen (mehr Reichweite,
    # keine zusaetzliche Generierung noetig).
    next_story = {"type": "story", "file": relative_path}
    with open(os.path.join(GENERATED_DIR, "next_story.json"), "w", encoding="utf-8") as f:
        json.dump(next_story, f, ensure_ascii=False, indent=2)

    save_state(state)
    print(f"Erstellt: {output_path} (Thema: {quote.get('theme')}, Musik: {'ja' if music_path else 'nein'})")
    print(caption)


if __name__ == "__main__":
    main()
