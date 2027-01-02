"""Grillbibel-Automatik: Auswahl, Texte, Karussell-Veroeffentlichung und ein kurzer Bildtest."""
import json
import os

import grillbibel_auswahl as wahl
import grillbibel_beitrag as gb
import grillbibel_daten as gd
import grillbibel_post as gp
import numpy as np
import publish

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))


def rezept(url, kat="rind", credit=""):
    return {"url": url, "name": url.title(), "kategorie": kat, "credit": credit, "methoden": ["gas"],
            "dauer": "~1 Std", "bild": "x.jpg", "beschreibung": "Lecker.", "varianten": [{
                "methode": "", "bild": "x.jpg", "zutaten_titel": "Zutaten — für 4 Personen",
                "werte": {"Gesamtdauer": "~1 Std", "Kerntemperatur": "75 °C"}, "tipp": "",
                "zutaten": ["800 g Rindergulasch, in Würfeln", "2 rote Zwiebeln, gehackt", "300 ml dunkles Bier"],
                "schritte": [{"titel": "Anbraten", "text": "Fleisch scharf anbraten."}]}]}


def log(*reels, beitraege=()):
    return {"reels": [{"url": u, "datum": d} for u, d in reels],
            "beitraege": [{"url": u, "datum": d} for u, d in beitraege]}


def test_startliste_dann_community_dann_wechsel():
    alle = [rezept("a"), rezept("b"), rezept("c", "fisch"), rezept("shotgun-shells"), rezept("neu", credit="@max")]
    assert wahl.naechstes_reel(alle, log())["url"] == "shotgun-shells"
    stand = log(("shotgun-shells", "2026-12-22"))
    assert wahl.naechstes_reel(alle, stand)["url"] == "neu"
    stand = log(("shotgun-shells", "2026-12-22"), ("neu", "2026-12-23"))
    assert wahl.naechstes_reel(alle, stand)["url"] == "c"  # andere Kategorie als zuletzt


def test_runde_beginnt_mit_dem_aeltesten_neu():
    alle = [rezept("a"), rezept("b")]
    assert wahl.naechstes_reel(alle, log(("b", "2026-12-22"), ("a", "2026-12-23")))["url"] == "b"


def test_rezepte_ohne_zutatenbilder_warten():
    alle = [rezept("a", credit="@max"), rezept("b")]
    assert wahl.naechstes_reel(alle, log(), lambda r: r["url"] == "b")["url"] == "b"
    assert wahl.naechstes_reel(alle, log(), lambda r: False)["url"] == "a"


def test_pausierte_rezepte_kommen_nicht(monkeypatch):
    monkeypatch.setattr(wahl, "PAUSE", {"schichtfleisch"})
    assert wahl.naechstes_reel([rezept("schichtfleisch", credit="@max"), rezept("b")], log())["url"] == "b"


def test_beitrag_gehoert_zum_reel_des_tages():
    alle = [rezept(c) for c in "abcdefgh"]
    stand = log()
    for tag in range(22, 30):
        r = wahl.naechstes_reel(alle, stand)
        stand["reels"].append({"url": r["url"], "datum": f"2026-12-{tag}"})
        b = wahl.naechster_beitrag(alle, stand)
        assert b["url"] == r["url"]
        stand["beitraege"].append({"url": b["url"], "datum": f"2026-12-{tag}"})


def test_beitrag_auch_ohne_offenes_reel():
    alle = [rezept(c) for c in "abcdefgh"]
    stand = log(("a", "2026-12-22"), beitraege=[("a", "2026-12-22")])
    assert wahl.naechster_beitrag(alle, stand)["url"] not in ("a", wahl.naechstes_reel(alle, stand)["url"])


def test_texte_vollstaendig_und_bilder_vorhanden():
    with open(gd.TEXTE, encoding="utf-8") as f:
        texte = json.load(f)
    with open(os.path.join(ROOT, "content", "grillbibel", "zutaten.json"), encoding="utf-8") as f:
        prompts = json.load(f)
    for url, t in texte.items():
        assert len(t["hook"]) == 3 and t["pointe"] and 2 <= len(t["zutaten"]) <= 5, url
        for bild, gross, _ in t["zutaten"]:
            assert gd.bild_da(bild) or bild in prompts, (url, bild)
            assert gross


def test_neues_rezept_bekommt_abgeleitete_texte():
    t = gd.texte_fuer(rezept("omas-gulasch"), {}, nur_fertige=False)
    assert [z[0] for z in t["zutaten"]] == ["rindfleisch", "zwiebel_rot", "bier"]
    assert t["zutaten"][0][1] == "800 g Rindergulasch" and len(t["hook"]) == 3


def test_partnerhinweis_nur_im_wischbeitrag_und_vorne_gekennzeichnet():
    texte = {"hook": ["A.", "B.", "C."], "pointe": "D."}
    r = {**rezept("x"), "anzeige": {"einleitung": "Fertig statt selbst gemischt", "produkt": "Ankerkraut Smoking Zeus"}}
    text = gp.caption(r, texte, "beitrag")
    assert text.startswith("Anzeige | ")
    assert "Fertig statt selbst gemischt: Ankerkraut Smoking Zeus." in text
    for ohne in (gp.caption(r, texte, "reel"), gp.caption(rezept("x"), texte, "beitrag"),
                 gp.caption({**r, "anzeige": None}, texte, "beitrag")):
        assert "Anzeige" not in ohne and "Ankerkraut" not in ohne


def test_caption_hat_hoechstens_fuenf_hashtags_und_credit():
    text = gp.caption(rezept("x", credit="@max"), {"hook": ["A.", "B.", "C."], "pointe": "D."}, "reel")
    assert text.count("#") <= 5 and "@max" in text and "Link in der Bio" in text


def test_kuerzen_nur_am_satzende():
    lang = "Nacken nehmen, also z. B. Duroc. Dann würzen. Dann warten."
    assert gb.kurz_text(lang, 45) == "Nacken nehmen, also z. B. Duroc. Dann würzen."


def test_karussell_container(monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    post = {"type": "carousel", "files": ["a_1.mp4", "a_2.jpg"], "caption": "c", "branch": "grillbibel-media"}
    publish.create_media_container("1", "t", post, True)
    out = capsys.readouterr().out
    assert '"media_type": "VIDEO"' in out and "grillbibel-media/a_2.jpg" in out
    assert '"children": "dry-run-1,dry-run-2"' in out and "CAROUSEL" in out


def test_reel_bilder_haben_inhalt():
    import grillbibel_reel as gr

    r = rezept("omas-gulasch")
    reel = gr.Reel(r, np.full((900, 1200, 3), 120, np.uint8), gd.texte_fuer(r, {}))
    for t in (.1, 2.7, reel.t1 + 1, reel.dauer - .5):
        bild = reel.bild(t)
        assert bild.shape == (1920, 1080, 3) and bild.std() > 5


def test_einsendung_wird_vollstaendig_und_kurz_genug_gemeldet():
    import grillbibel_einsendungen as ge

    text = ge.rezept_text({"id": 2, "title": "Schaschlik", "author_name": "Jan", "contact": "a@b.de",
                           "link": "https://youtu.be/x", "methods": ["gas"], "ingredients": "x" * 9000,
                           "steps": None, "dateien": ["https://datei"]})
    assert all(t in text for t in ("Schaschlik", "Jan · a@b.de", "youtu.be/x", "Gasgrill", "https://datei", "Nr. 2"))
    assert len(text) < 4096
    foto = ge.foto_text({"id": 1, "recipe_slug": "steak", "comment": "y" * 900, "author_name": None})
    assert len(foto) <= 1024 and "rezepte/steak/" in foto


def test_eigener_bot_geht_vor_und_tiktok_text(monkeypatch):
    import grillbibel_telegram as gt

    class Antwort:
        ok, status_code = True, 200

    urls = []
    monkeypatch.setattr(gt.requests, "post", lambda url, **k: urls.append(url) or Antwort())
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "ALT")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    monkeypatch.delenv("GRILLBIBEL_TELEGRAM_BOT_TOKEN", raising=False)
    gt.telegram("sendMessage", {})
    monkeypatch.setenv("GRILLBIBEL_TELEGRAM_BOT_TOKEN", "NEU")
    gt.telegram("sendMessage", {})
    assert "botALT/" in urls[0] and "botNEU/" in urls[1]
    text = gp.tiktok_caption(rezept("x"), {"hook": ["A.", "B.", "C."], "pointe": "D."})
    assert "#" not in gt.text_fuer("tiktok", {"name": "X", "tiktok_caption": text})
    assert gt.kopierfeld("Käse & <Bacon> #bbq")["text"] == "<code>Käse &amp; &lt;Bacon&gt; #bbq</code>"


def test_tiktok_name_mit_platzhalter(monkeypatch):
    import pytest
    import tiktok_story_publish as tt

    monkeypatch.setattr(tt.SESSION, "get", lambda *a, **k: None)
    for name, erlaubt in (("Grillbibel", True), ("Kaufkraft.check", False)):
        monkeypatch.setattr(tt, "_check", lambda *a, n=name: {"data": {"user": {"display_name": n}}})
        if erlaubt:
            tt.check_account("t", "*grill*")
        else:
            with pytest.raises(RuntimeError):
                tt.check_account("t", "*grill*")


def test_wischbeitrag_beginnt_mit_name_und_zutaten():
    import grillbibel_beitrag as gb
    v = {"methode": "", "bild": "", "werte": {"Menge": "4"}, "zutaten_titel": "Zutaten — für 4 Personen",
         "zutaten": ["1 kg Nacken"], "dazu": [], "schritte": [{"titel": "A", "text": "B."}], "tipp": ""}
    seiten = gb.seiten({**rezept("x"), "name": "Schaschlik", "varianten": [v]}, v, "foto.jpg")
    assert "Schaschlik</h2>" in seiten[0][1] and "Zutaten · für 4 Personen" in seiten[0][1]
    assert "1 kg Nacken" in seiten[0][1] and len(seiten) <= gb.MAX_SEITEN


def test_statistik_text():
    import grillbibel_einsendungen as ge
    s = {"tag": "2026-12-22", "summen": {"besuch": {"tag": 1234, "woche": 2000, "gesamt": 2000}},
         "listen": {"besuch": [["instagram", 1200], ["direkt", 34]], "seite": [["start", 9], ["pulled-pork", 5]]}}
    text = ge.statistik_text(s)
    assert "Besuche: 1.234" in text and "1. Instagram: 1.200" in text and "2. Pulled Pork: 5" in text
    assert "Klicks auf Partnerlinks: 0" in text and "Shop-Klicks" not in text


def test_vorgang_szenen_und_bilder_vorhanden():
    import inspect

    import grillbibel_vorgang as vg
    with open(gd.TEXTE, encoding="utf-8") as f:
        texte = json.load(f)
    for url, t in texte.items():
        assert 2 <= len(t["vorgang"]) <= 7, url
        for art, wort, zutaten, *rest in t["vorgang"]:
            opt = rest[0] if rest else {}
            erlaubt = inspect.signature(vg.SZENEN[art].__init__).parameters
            assert wort and set(opt) - vg.ANGABEN <= set(erlaubt), (url, art)
            namen = zutaten + opt.get("stuecke", []) + (opt["drin"] if isinstance(opt.get("drin"), list) else []) + [opt[k] for k in ("zu", "ganz", "mit", "huelle", "papier", "giessen") if k in opt]
            for name in namen:
                assert gd.bild_da(name) or gd.bild_da("s_" + name) or name in vg.FARBEN, (url, name)


def test_automatische_szenen_fuer_neue_rezepte():
    import grillbibel_reel as gr
    import grillbibel_vorgang as vg
    r = rezept("gulasch")
    r["methoden"] = ["dutch"]
    szenen = vg.automatisch(r, ["rindfleisch", "zwiebel", "bier"])
    assert [s[0] for s in szenen] == ["pfanne", "topf"]
    r["methoden"], r["varianten"][0]["schritte"] = ["ohne"], [{"titel": "Fertig", "text": ""}]
    assert vg.automatisch(r, ["mayo", "senf"])[0][0] == "ruehren"
    assert vg.automatisch(r, ["rub"])[0][2] == ["rub"]
    foto = np.full((300, 300, 3), 120, np.uint8)
    for bilder in (["rindfleisch", "zwiebel"], ["mayo", "senf"], ["rub", "salz_pfeffer"]):
        texte = {"hook": ["A.", "B.", "C."], "pointe": "D.", "zutaten": [[b, b, ""] for b in bilder]}
        reel = gr.Reel(r, foto, texte)
        assert reel.bild(reel.t1 + 1).shape == (1920, 1080, 3)


def test_rub_bleibt_im_naechsten_schritt():
    import grillbibel_reel as gr
    texte = {"hook": ["A.", "B.", "C."], "pointe": "D.", "zutaten": [["schweinenacken", "Nacken", ""], ["rub", "Rub", ""]],
             "vorgang": [["wuerzen", "Würzen", ["schweinenacken"]], ["garen", "Garen", ["schweinenacken"]]]}
    reel = gr.Reel(rezept("a"), np.full((300, 300, 3), 120, np.uint8), texte)
    roh = gr.vorgang.Kueche(reel, gr.zutat_bild).geraet("schweinenacken", 840)
    assert np.abs(reel.szenen[1][1].roh.astype(int) - roh).max() > 60


def test_verschickte_vorschau_wird_gepostet(tmp_path, monkeypatch):
    alle, plan = [rezept("a"), rezept("b")], tmp_path / "plan.json"
    assert gp.geplant(alle, log(), str(plan)) is None
    plan.write_text(json.dumps({"url": "b", "nach": 0}))
    assert gp.geplant(alle, log(), str(plan))["url"] == "b"
    assert gp.geplant(alle, log(("b", "2026-12-25")), str(plan)) is None  # schon gepostet
    monkeypatch.setattr(wahl, "PAUSE", {"b"})
    assert gp.geplant(alle, log(), str(plan)) is None


def test_vorschau_nur_einmal_und_nur_wenn_verschickt(tmp_path, monkeypatch):
    import pytest
    plan, gesendet = tmp_path / "plan.json", []
    original = gp.geplant
    monkeypatch.setattr(gp, "PLAN", str(plan))
    monkeypatch.setattr(gp, "geplant", lambda r, lg: original(r, lg, str(plan)))
    monkeypatch.setattr(gd, "AUSGABE", str(tmp_path / "aus"))
    monkeypatch.setattr(gd, "lade_rezepte", lambda: [rezept("a")])
    monkeypatch.setattr(gd, "lade_log", log)
    monkeypatch.setattr(gp, "baue_reel", lambda r, ziel: None)
    monkeypatch.setattr(gp.tg, "video", lambda pfad, text: False)
    with pytest.raises(SystemExit):
        gp.vorschau()
    assert not plan.exists()
    monkeypatch.setattr(gp.tg, "video", lambda pfad, text: gesendet.append(text) or True)
    gp.vorschau()
    gp.vorschau()
    assert len(gesendet) == 1 and json.loads(plan.read_text())["url"] == "a"


def test_website_kurz_weg_dann_github(monkeypatch):
    class Antwort:
        def __init__(self, code):
            self.status_code = code
    urls = []
    monkeypatch.setattr(gd.time, "sleep", lambda s: None)
    monkeypatch.setattr(gd.requests, "get",
                        lambda url, **k: urls.append(url) or Antwort(503 if url.startswith(gd.SEITE) else 200))
    assert gd.hole(gd.SEITE + "rezepte.json").status_code == 200
    assert len(urls) == 5 and urls[-1] == gd.QUELLE + "rezepte.json"


def test_reel_zum_schon_geposteten_wischbeitrag_kommt_als_naechstes():
    alle = [rezept("a"), rezept("b"), rezept("c", "fisch"), rezept("d", "beilagen")]
    stand = log(("a", "2026-12-24"), beitraege=[("b", "2026-12-25")])
    assert wahl.naechstes_reel(alle, stand)["url"] == "b"


def test_vorgestellte_zutaten_kommen_in_den_schritten_vor():
    """Was in der Zutatenliste des Reels steht, muss danach auch zu sehen sein (Oel, Sossen und Gewuerze als Farbe)."""
    import grillbibel_vorgang as vg
    gleich = {"cheddar_jalapeno": "cheddar", "ei": "ei_gekocht"}
    with open(gd.TEXTE, encoding="utf-8") as f:
        texte = json.load(f)
    for url, t in texte.items():
        schritte = json.dumps(t["vorgang"], ensure_ascii=False)
        for bild, name, _ in t["zutaten"]:
            if bild in vg.PULVER or bild == "holz" or (bild in vg.FARBEN and bild not in ("zitrone", "limette", "orange", "ei")):
                continue
            assert f'"{bild}' in schritte or f'"{gleich.get(bild)}"' in schritte or \
                (bild == "bacon" and "Bacon" in schritte), (url, name)


def test_reel_mit_fuenf_zutaten():
    import grillbibel_reel as gr
    with open(gd.TEXTE, encoding="utf-8") as f:
        texte = json.load(f)["lachs-vom-grill"]
    assert len(texte["zutaten"]) == 5
    reel = gr.Reel(rezept("lachs-vom-grill"), np.full((300, 300, 3), 120, np.uint8), texte)
    for t in (3, 5, reel.t1 - .1, reel.t1 + 1, reel.t2 - .1):
        assert reel.bild(t).shape == (1920, 1080, 3)


def test_rezept_des_tages_kommt_am_tag_nach_dem_letzten_reel(monkeypatch):
    import grillbibel_post as gp

    monkeypatch.setattr(gp, "heute", lambda: "2026-12-31")
    assert gp.naechster_tag({"reels": [{"url": "a", "datum": "2026-12-31"}]}) == "2027-01-01"
    monkeypatch.setattr(gp, "heute", lambda: "2027-01-03")  # ein Tag ausgefallen
    assert gp.naechster_tag({"reels": [{"url": "a", "datum": "2026-12-31"}]}) == "2027-01-03"


def test_stand_bleibt_gleich_wenn_die_website_das_reel_eintraegt(monkeypatch):
    import grillbibel_post as gp

    monkeypatch.setattr(gp.gd, "texte_fuer", lambda r: {"hook": ["x"]})
    r = {"url": "steak", "name": "Steak", "reel_datum": "", "datum": "2026-12-01"}
    assert gp.stand(r) == gp.stand({**r, "reel_datum": "2027-01-02"})
    assert gp.stand(r) != gp.stand({**r, "name": "Rib Eye"})
