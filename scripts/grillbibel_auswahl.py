"""Welches Rezept ist dran? Reel taeglich, zwei Tage spaeter der Wischbeitrag zum selben Rezept."""
from datetime import date, timedelta

START = ["shotgun-shells", "tornado-kartoffeln"]  # die von Hand gebauten Reels zuerst
ABSTAND_TAGE = 2
PAUSE = {"schichtfleisch"}  # Foto auf der Website zeigt Spiesse. Nach dem Fototausch hier entfernen.


def naechstes_reel(rezepte, log, fertig=lambda rezept: True):
    """Noch nie gepostete zuerst: Startliste, dann Community-Rezepte, dann im Wechsel der Kategorien.
    Rezepte, zu denen noch Zutatenbilder fehlen (fertig() ist False), muessen warten.
    Sind alle durch, kommt das am laengsten zurueckliegende wieder."""
    rezepte = [r for r in rezepte if r["url"] not in PAUSE] or rezepte
    letzte = {}
    for i, e in enumerate(log["reels"]):
        letzte[e["url"]] = i
    da = {r["url"]: r for r in rezepte}
    offen = [r for r in rezepte if r["url"] not in letzte]
    for url in START:
        if url in da and url not in letzte:
            return da[url]
    vorher = [da[e["url"]]["kategorie"] for e in log["reels"][-3:] if e["url"] in da]
    if not offen:
        return min(rezepte, key=lambda r: letzte[r["url"]])

    zuletzt = {}  # Kategorie -> Platz des letzten Posts
    for i, e in enumerate(log["reels"]):
        if e["url"] in da:
            zuletzt[da[e["url"]]["kategorie"]] = i
    anteil = {}
    for r in offen:
        anteil[r["kategorie"]] = anteil.get(r["kategorie"], 0) + 1

    def rang(r):
        kat = r["kategorie"]
        return (not fertig(r), not r.get("credit"), bool(vorher) and kat == vorher[-1], zuletzt.get(kat, -1),
                -anteil[kat], rezepte.index(r))
    return min(offen, key=rang)


def naechster_beitrag(rezepte, log, heute=None):
    """Aeltestes Reel, das mindestens ABSTAND_TAGE her ist und seitdem noch keinen Wischbeitrag hatte."""
    heute = heute or date.today()
    da = {r["url"]: r for r in rezepte}
    for e in log["reels"]:
        tag = date.fromisoformat(e["datum"])
        if e["url"] not in da or heute - tag < timedelta(days=ABSTAND_TAGE):
            continue
        if not any(b["url"] == e["url"] and b["datum"] >= e["datum"] for b in log["beitraege"]):
            return da[e["url"]]
    return None
