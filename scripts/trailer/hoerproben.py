"""Ton fuer den Grillbibel-Trailer: Erzaehler (Abschnitte), Mitschrift mit Wortzeiten, Musik (Workflow, Ausgabe out/)."""
import json
import os
import subprocess

import requests

KEY = os.environ["POLLI_TOKEN"]
API = "https://gen.pollinations.ai/v1/audio/"
KOPF = {"Authorization": f"Bearer {KEY}"}
ART = ("Deutscher Trailer-Sprecher, tiefe, rauchige, warme Maennerstimme, kraftvoll und mitreissend, mit einem Grinsen in der Stimme, "
       "zuegiges Tempo, akzentfreies Hochdeutsch.")
TEXTE = {
    "01": "Schluss mit Grillen nach Gefühl!",
    "02": "Das hier ist: die Grillbibel.",
    "03": "Fleisch, Fisch, Beilagen, Saucen. Alles an einem Ort. Kostenlos und ohne Anmeldung.",
    "04": "Such dir dein Rezept aus und leg los: genaue Zutaten, genaue Zeiten, die perfekte Kerntemperatur. Schritt für Schritt.",
    "05": "Egal ob Gasgrill, Holzkohle oder Dutch Oven.",
    "06": "Ribs, die vom Knochen fallen. Steaks auf den Punkt. Saucen, die süchtig machen.",
    "07": "Aber das Beste an der Grillbibel? Das bist du!",
    "08": "Schick uns dein bestes Rezept und zeig allen, was du draufhast.",
    "09": "Deine Rezepte. Dein Feuer. Deine Grillcommunity.",
    "10": "Die Grillbibel Punkt D E. Link in der Bio. Und jetzt: Feuer an!",
}
MUSIK = ("Gritty southern blues rock trailer music, stomping kick and handclaps, dirty slide guitar riff, 110 BPM. Structure: 4 seconds "
         "sparse tense intro, then big drop with full band, driving verse, short breakdown with only stomps and claps at 36 seconds, "
         "then the biggest final chorus and one hard final hit as ending. Instrumental, no vocals, punchy modern mix.")

os.makedirs("out", exist_ok=True)
for n, text in TEXTE.items():
    for versuch in range(3):
        r = requests.post(API + "speech", headers=KOPF, timeout=300, json={
            "model": "google/gemini-3.8-flash-tts", "input": text, "voice": "Algenib", "instructions": ART, "response_format": "wav"})
        print(n, r.status_code, len(r.content), "" if r.ok else r.text[:200], flush=True)
        if r.ok and len(r.content) > 5000:
            break
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", "pipe:0", "-ar", "48000", "-ac", "1", f"out/v{n}.wav"], input=r.content,
                   check=True)
    with open(f"out/v{n}.wav", "rb") as f:
        t = requests.post(API + "transcriptions", headers=KOPF, timeout=300, files={"file": (f"v{n}.wav", f, "audio/wav")},
                          data={"model": "openai/whisper-large-v3-turbo", "language": "de", "response_format": "verbose_json",
                                "timestamp_granularities[]": "word"})
    print("  ", t.status_code, t.text[:200].replace("\n", " "), flush=True)
    if t.ok:
        with open(f"out/v{n}.json", "w", encoding="utf-8") as f:
            json.dump(t.json(), f, ensure_ascii=False)
for i in (1, 2):
    r = requests.post(API + "speech", headers=KOPF, timeout=500, json={
        "model": "elevenlabs/music-v2", "input": MUSIK, "duration": 62, "instrumental": True, "response_format": "mp3"})
    print("musik", i, r.status_code, len(r.content), "" if r.ok else r.text[:300], flush=True)
    if r.ok:
        with open(f"out/song{i}.mp3", "wb") as f:
            f.write(r.content)
