# ruff: noqa: E501
"""Musik und Figuren-Stimmen fuer ARCADE RIVALS ueber pollinations.ai erzeugen.

Laeuft im Workflow party_audio.yml (Secret POLLI_TOKEN, im Skript als POLLINATIONS_API_KEY). Ergebnisse:
  platform/public/music/<name>.mp3       Instrumental-Songs (ElevenLabs Music), fuer Online-Spiel und Reels
  assets/party/voices/<figur>_<wort>.wav Ausrufe der Figuren (Qwen-TTS mit Stimmprobe + Emotions-Anweisung)

python scripts/party/gen_audio_pollinations.py --music [--only lobby,sumoice] --voices [--chars rex,lumi]
"""
import argparse
import io
import os
import subprocess
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_voices import LINES, slug  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
API = "https://gen.pollinations.ai/v1/audio/speech"
MUSIC_DIR = os.path.join(ROOT, "platform", "public", "music")   # Online-Spiel und Reels lesen von hier
VOICE_DIR = os.path.join(ROOT, "assets", "party", "voices")
REF_URL = "https://raw.githubusercontent.com/5hitcake/IGautomation/main/assets/party/voices/ref/{key}.wav"

STYLE = ("Instrumental retro video game music, modern synthwave production with 8-bit chiptune accents, punchy drums, "
         "warm analog synth bass, bright catchy lead melody, clean mix, no vocals, loopable")
# nur Stilbeschreibungen (keine Namen von Spielen, Kuenstlern oder Marken, sonst lehnt das Modell ab)
MUSIC = {
    "lobby": "Menu theme: very catchy earworm hook that repeats, bouncy and cheerful, light groove, 112 BPM",
    "sumoice": "Energetic and driving, icy shimmering arpeggios and glassy bells, slippery playful bass, 132 BPM",
    "blockstack": "Playful but tense puzzle music, staccato synth plucks, ticking groove, 140 BPM",
    "snakes": "Fast neon chase music, laser arpeggios, pulsing bass, 150 BPM",
    "coinmaze": "Mischievous sneaky funk, wobbly synth bass, cheeky lead, 128 BPM",
    "quadpong": "Sporty bouncy electro, ping-pong style percussion, call-and-response melody, 124 BPM",
    "bombgrid": "Tense and dramatic minor key, ticking hi-hats, fuse-like risers, punchy hits, 136 BPM",
    "lavaclimb": "Heroic and rising, epic synth brass, building tension, 145 BPM",
}

# Figur -> (Stimm-Anweisung). Klangfarbe kommt aus der Stimmprobe assets/party/voices/ref/<figur>.wav
VOICES = {
    "lumi": "Cute anime girl voice, high-pitched, bubbly and super expressive, like a cheerful anime heroine; exaggerated emotion, short exclamation.",
    "nyx": "Cute anime girl voice, slightly cooler and teasing but still adorable and very emotional, like a playful anime rival; short exclamation.",
    "sol": "Young energetic anime boy voice, bright, cocky and enthusiastic, very expressive; short exclamation.",
    "rex": "Wild energetic young man voice, medium pitch (not deep), loud, hot-headed and very emotional like an anime rival; short exclamation.",
}
# zum Text passende Stimmung
MOOD = {
    "YES!": "triumphant", "HAHA": "laughing happily", "NICE!": "pleased", "WOO!": "cheering wildly", "GO!": "pumped up",
    "YEAH!": "excited", "NO!": "shocked", "OOPS": "embarrassed", "EEK!": "startled, squeaky", "WHAT?": "outraged, surprised",
    "NOOO": "dramatically devastated", "BYE..": "sad but cute", "UGH..": "frustrated", "HEHE": "mischievous giggle",
    "EASY": "smug and cocky", "GOTCHA": "playfully triumphant", "WIN": "overjoyed, celebrating",
}


def post(payload, key, tries=3):
    for k in range(tries):
        r = requests.post(API, json=payload, headers={"Authorization": f"Bearer {key}"}, timeout=300)
        if r.ok and r.content and len(r.content) > 2000:
            return r.content
        print(f"  Versuch {k + 1}: HTTP {r.status_code} {r.text[:300] if not r.ok else 'leer'}", flush=True)
        if r.status_code in (400, 401, 402, 403):   # Ablehnung/Guthaben: Wiederholen hilft nicht
            break
        time.sleep(5 * (k + 1))
    raise RuntimeError(f"Pollinations-Fehler fuer {payload.get('model')}")


def to_wav(data, path, sr=22050):
    """Beliebiges Audio (mp3/wav) -> mono WAV, Stille am Rand entfernt, normalisiert."""
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", "pipe:0", "-ac", "1", "-ar", str(sr),
                    "-af", "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,loudnorm=I=-16:TP=-1.5",
                    path], input=data, check=True)


def music(key, only, duration):
    os.makedirs(MUSIC_DIR, exist_ok=True)
    for name, desc in MUSIC.items():
        if only and name not in only:
            continue
        print(f"Musik {name} …", flush=True)
        prompt = f"{desc}. {STYLE}"
        try:
            data = post({"model": "elevenlabs/music-v2", "input": prompt, "duration": duration,
                         "instrumental": True, "response_format": "mp3"}, key)
        except RuntimeError:
            try:
                print("  Ersatz: Stable Audio", flush=True)
                data = post({"model": "stability-ai/stable-audio-3-medium", "input": prompt, "duration": duration,
                             "negative_prompt": "vocals, singing, speech", "response_format": "mp3"}, key)
            except RuntimeError as e:
                print(f"  FEHLER {name}: {e}", flush=True)
                continue
        path = os.path.join(MUSIC_DIR, f"{name}.mp3")
        # einheitliche Lautheit, 44.1 kHz Stereo, 160 kbit/s
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", "pipe:0", "-ar", "44100", "-af", "loudnorm=I=-14:TP=-1.5",
                        "-b:a", "160k", path], input=data, check=True)
        print(f"  -> {path} ({os.path.getsize(path) // 1024} KB)", flush=True)


def voices(key, chars):
    os.makedirs(VOICE_DIR, exist_ok=True)
    for ch, style in VOICES.items():
        if chars and ch not in chars:
            continue
        for word, text in LINES.items():
            instr = f"{style} Mood: {MOOD.get(word, 'excited')}."
            payload = {"model": "qwen/qwen-audio-3.1-tts-plus", "input": text, "instructions": instr,
                       "reference_audio": REF_URL.format(key=ch), "response_format": "wav"}
            try:
                data = post(payload, key)
            except RuntimeError:
                # Ersatz: Gemini-TTS mit Emotions-Anweisung
                voice = {"lumi": "Leda", "nyx": "Kore", "sol": "Puck", "rex": "Fenrir"}[ch]
                try:
                    data = post({"model": "google/gemini-3.8-flash-tts", "input": text, "voice": voice, "instructions": instr,
                                 "response_format": "wav"}, key)
                except RuntimeError as e:
                    print(f"  FEHLER {ch} {word}: {e}", flush=True)
                    continue
            path = os.path.join(VOICE_DIR, f"{ch}_{slug(word)}.wav")
            to_wav(io.BytesIO(data).getvalue(), path)
            print(f"Stimme {ch} {word!r} -> {path}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--music", action="store_true")
    ap.add_argument("--only", default="", help="nur diese Songs, Komma-getrennt")
    ap.add_argument("--duration", type=int, default=60)
    ap.add_argument("--voices", action="store_true")
    ap.add_argument("--chars", default="", help="nur diese Figuren, Komma-getrennt (lumi,nyx,sol,rex)")
    args = ap.parse_args()
    key = os.environ.get("POLLINATIONS_API_KEY")
    if not key:
        sys.exit("POLLINATIONS_API_KEY fehlt")
    if args.voices:
        voices(key, [x for x in args.chars.split(",") if x])
    if args.music:
        music(key, [x for x in args.only.split(",") if x], args.duration)


if __name__ == "__main__":
    main()
