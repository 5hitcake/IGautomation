"""Hoerproben fuer den Grillbibel-Trailer: Erzaehlerstimmen und Musik (laeuft im Workflow, Ausgabe nach out/)."""
import asyncio
import os
import subprocess

import requests

KEY = os.environ["POLLI_TOKEN"]
API = "https://gen.pollinations.ai/v1/audio/speech"
TEXT = ("Schluss mit Grillen nach Gefühl. Das ist die Grillbibel! Über sechzig Rezepte, mit exakten Zeiten und Temperaturen. "
        "Und das Beste kommt von dir: Schick uns dein bestes Rezept!")
ART = ("Deutscher Trailer-Sprecher, tiefe, rauchige, warme Maennerstimme, kraftvoll und mitreissend, mit einem Grinsen in der Stimme, "
       "zuegiges Tempo, akzentfreies Hochdeutsch.")
MUSIK = {
    "rock": "Gritty southern blues rock trailer music, stomping kick and handclaps, dirty slide guitar riff, big drop, 110 BPM",
    "hybrid": "Epic cinematic trailer with heavy stomps, distorted guitars, braams and risers, building to a huge energetic climax, 120 BPM",
}


def polli(name, daten):
    r = requests.post(API, json=daten, headers={"Authorization": f"Bearer {KEY}"}, timeout=400)
    print(name, r.status_code, len(r.content), "" if r.ok else r.text[:300], flush=True)
    if r.ok and len(r.content) > 2000:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", "pipe:0", "-af", "loudnorm=I=-16:TP=-1.5", "-b:a", "192k",
                        f"out/{name}.mp3"], input=r.content, check=False)


async def edge(name, stimme, **kw):
    import edge_tts
    try:
        await edge_tts.Communicate(TEXT, stimme, **kw).save(f"out/{name}.mp3")
        print(name, "ok", flush=True)
    except Exception as exc:  # einzelne Stimme darf fehlen
        print(name, type(exc).__name__, exc, flush=True)


os.makedirs("out", exist_ok=True)
try:
    for m in requests.get("https://gen.pollinations.ai/v1/models", headers={"Authorization": f"Bearer {KEY}"}, timeout=60).json()["data"]:
        if any(w in str(m).lower() for w in ("tts", "speech", "music", "audio")):
            print("MODELL", str(m)[:400])
except Exception as exc:
    print("Modelle:", type(exc).__name__)
asyncio.run(edge("edge-killian", "de-DE-KillianNeural", rate="+6%", pitch="-6Hz"))
asyncio.run(edge("edge-florian", "de-DE-FlorianMultilingualNeural", rate="+6%"))
for v in ("Algenib", "Fenrir", "Charon"):
    polli(f"gemini-{v.lower()}", {"model": "google/gemini-3.8-flash-tts", "input": TEXT, "voice": v, "instructions": ART,
                                  "response_format": "wav"})
for n, p in MUSIK.items():
    polli(f"musik-{n}", {"model": "elevenlabs/music-v2", "input": p + ". Instrumental, no vocals, punchy modern mix.", "duration": 30,
                         "instrumental": True, "response_format": "mp3"})
