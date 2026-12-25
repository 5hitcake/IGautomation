"""Welches Rezept ist dran? Taeglich ein Reel und ein Wischbeitrag, moeglichst zum Reel des Tages."""
START = ["shotgun-shells", "tornado-kartoffeln"]  # die von Hand gebauten Reels zuerst
VORAUS = 3  # so viele kuenftige Reels nimmt ein Ersatz-Beitrag nicht vorweg
PAUSE = set()  # Rezepte, die (noch) nicht gepostet werden sollen, z.B. {"pulled-pork"}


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

    schon_gewischt = {e["url"] for e in log.get("beitraege", [])}  # Wischbeitrag ist online, das Reel fehlt noch

    def rang(r):
        kat = r["kategorie"]
        return (not fertig(r), r["url"] not in schon_gewischt, not r.get("credit"), bool(vorher) and kat == vorher[-1], zuletzt.get(kat, -1),
                -anteil[kat], rezepte.index(r))
    return min(offen, key=rang)


def naechster_beitrag(rezepte, log, fertig=lambda rezept: True):
    """Jeden Tag einer: zum neuesten Reel, das noch keinen Wischbeitrag hatte (normalerweise das von heute).
    Fehlt so ein Reel, kommt ein Rezept, dessen Reel erst spaeter dran ist."""
    da = {r["url"]: r for r in rezepte}

    def anzahl(art, url):
        return sum(e["url"] == url for e in log[art])

    for e in reversed(log["reels"]):
        if e["url"] in da and anzahl("beitraege", e["url"]) < anzahl("reels", e["url"]):
            return da[e["url"]]

    voraus = {"reels": list(log["reels"])}
    for _ in range(VORAUS):
        voraus["reels"].append({"url": naechstes_reel(rezepte, voraus, fertig)["url"]})
    frei = [r for r in rezepte if not anzahl("beitraege", r["url"])] or rezepte
    return naechstes_reel(frei, voraus, fertig)
