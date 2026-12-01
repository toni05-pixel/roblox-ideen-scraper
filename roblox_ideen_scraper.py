#!/usr/bin/env python3
"""
Roblox-Ideen-Scraper (YouTube Shorts)
=====================================
Sammelt die Titel von Roblox-Story-Shorts ("In this town ...", "In this world ...")
ueber die offizielle YouTube Data API v3 und schreibt sie als Notiz in deinen
Obsidian-Vault (plus eine CSV-Tabelle fuer Excel).

Start:  Doppelklick auf start.bat   (oder:  python roblox_ideen_scraper.py)

Jeder Lauf macht dort weiter, wo der letzte aufgehoert hat. Google erlaubt
nur eine bestimmte Menge Anfragen pro Tag, also: jeden Tag einmal starten,
dann werden es immer mehr Ideen.
"""

import csv
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path

# =========================== EINSTELLUNGEN ===========================

# Hierhin kommt die fertige Notiz (dein Obsidian-Vault), z. B. r"C:\Users\DU\Obsidian\MeinVault".
# Leer lassen -> die Notiz wird neben dem Skript gespeichert.
VAULT_ORDNER = r""
NOTIZ_NAME = "scraped roblox ideen.md"

# Wonach auf YouTube gesucht wird. Du kannst hier beliebig eigene Begriffe ergaenzen.
SUCHBEGRIFFE = [
    "#inthistown",
    "in this town roblox",
    "in this town everybody except me roblox",
    "in this town everyone has to roblox",
    "in this world roblox",
    "in this world everyone roblox",
    "#inthisworld roblox",
    "in this school roblox",
    "in this family roblox",
    "roblox animation in this town",
]

# Jede Suche wird in diesen Sortierungen ausgefuehrt (mehr Abwechslung).
SORTIERUNGEN = ["viewCount", "relevance", "date"]

SEITEN_PRO_SUCHE = 2          # pro Lauf; eine Seite = bis zu 50 Videos
MAX_SUCHAUFRUFE = 60          # pro Lauf. Google erlaubt ca. 100 Suchen pro Tag.

# Kanaele, die solche Videos machen, komplett durchsuchen (bringt die meisten Ideen).
KANAELE_DURCHSUCHEN = True
MIN_TREFFER_PRO_KANAL = 2     # ab so vielen passenden Videos wird ein Kanal durchsucht
MAX_VIDEOS_PRO_KANAL = 500
MAX_KANAELE_PRO_LAUF = 150

MAX_DAUER_SEKUNDEN = 180      # Shorts sind hoechstens 3 Minuten lang
MAX_ZEILEN_IN_NOTIZ = 1000    # die CSV-Datei enthaelt immer alle

# Ein Titel zaehlt als Treffer, wenn eines dieser Muster vorkommt.
MUSTER = [
    r"\bin (?:this|a|my|our) (?:town|world|city|school|house|home|family|village|country|"
    r"island|server|game|universe|hotel|neighbou?rhood|kingdom|prison|class|planet|land|"
    r"dimension|place|apartment|restaurant|hospital|street|mall|zoo|forest|jungle)\b",
    r"\b(?:everyone|everybody)\b.{0,80}\bexcept (?:me|my)\b",
    r"#inthis(?:town|world)",
]

# =====================================================================

ORDNER = Path(__file__).resolve().parent
DATEN = ORDNER / "daten"
STATUS_DATEI = DATEN / "status.json"
ERGEBNIS_DATEI = DATEN / "ergebnisse.json"
CSV_DATEI = ORDNER / "ergebnisse.csv"
KEY_DATEI = ORDNER / "api_key.txt"

API_URL = "https://www.googleapis.com/youtube/v3/"
MUSTER_RE = [re.compile(m, re.IGNORECASE) for m in MUSTER]
START_RE = re.compile(r"\b(?:in (?:this|a|my|our) \w+|everyone|everybody)\b", re.IGNORECASE)
EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF"
    "\U0001F1E6-\U0001F1FF\uFE0F\u200D\u20E3]+"
)
ANHANG_RE = re.compile(
    r"^(?:roblox|animation|animated|ai|story|stories|shorts?|funny|meme|brookhaven|"
    r"part \d+|pt\.? ?\d+|[\s,&+])+$",
    re.IGNORECASE,
)

zaehler = Counter()  # zaehlt die API-Aufrufe


class TageslimitErreicht(Exception):
    pass


class NichtGefunden(Exception):
    pass


# ----------------------------- Hilfsfunktionen -----------------------------

def lade_json(pfad, standard):
    try:
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return standard


def speichere_json(pfad, daten):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, indent=1)
    os.replace(tmp, pfad)


def lies_api_key():
    key = os.environ.get("YT_API_KEY", "").strip()
    if not key and KEY_DATEI.exists():
        for zeile in KEY_DATEI.read_text(encoding="utf-8-sig").splitlines():
            zeile = zeile.strip()
            if zeile and not zeile.startswith("#"):
                key = zeile
                break
    if not key or "HIER" in key.upper():
        print("\n[!] Kein API-Key gefunden.")
        print(f"    Oeffne die Datei {KEY_DATEI.name} und fuege deinen YouTube-API-Key ein.")
        print("    Wie du einen Key bekommst, steht in ANLEITUNG.txt.")
        sys.exit(1)
    return key


def passt(titel):
    return any(m.search(titel) for m in MUSTER_RE)


def saeubern(text):
    text = re.sub(r"#\w+", " ", text)
    text = EMOJI_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def zerlege_titel(titel):
    """Gibt (idee, einleitung) zurueck.
    'HUSS HUSS HUSS! In this town everybody ... 🌌 #roblox'
      -> ('In this town everybody ...', 'HUSS HUSS HUSS!')"""
    text = saeubern(titel)
    # Anhaengsel wie "| Roblox Animation" entfernen
    teile = re.split(r"\s+[|–—]\s+|\s+-\s+", text)
    teile = [t for t in teile if t and not ANHANG_RE.match(t)] or [text]
    text = " - ".join(teile)

    einleitung = ""
    m = START_RE.search(text)
    if m and m.start() > 0:
        einleitung = text[: m.start()].strip(" -|:,")
        text = text[m.start():]
    idee = text.strip(" -|:,.")
    if idee:
        idee = idee[0].upper() + idee[1:]
    return idee or saeubern(titel) or titel.strip(), einleitung


def normal(text):
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def dauer_in_sekunden(iso):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def zahl(n):
    return f"{int(n):,}".replace(",", ".")


def kurz_zahl(n):
    if n is None:
        return "–"
    n = int(n)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".replace(".", ",") + " Mio."
    if n >= 10_000:
        return f"{n / 1000:.0f} Tsd."
    return zahl(n)


# ------------------------------- API-Aufrufe -------------------------------

API_KEY = None
IGNORIERT = set()  # zu lange Videos oder Titel ohne Treffer


def api(methode, **parameter):
    parameter["key"] = API_KEY
    url = API_URL + methode + "?" + urllib.parse.urlencode(parameter)
    for versuch in range(4):
        try:
            zaehler[methode] += 1
            with urllib.request.urlopen(url, timeout=30) as antwort:
                return json.load(antwort)
        except urllib.error.HTTPError as fehler:
            text = fehler.read().decode("utf-8", "replace")
            try:
                info = json.loads(text)["error"]
                grund = (info.get("errors") or [{}])[0].get("reason", "")
                meldung = info.get("message", "")
            except (ValueError, KeyError, TypeError):
                grund, meldung = "", text[:200]
            if grund in ("quotaExceeded", "dailyLimitExceeded"):
                raise TageslimitErreicht()
            if fehler.code == 404 or grund in ("playlistNotFound", "channelNotFound", "videoNotFound"):
                raise NichtGefunden()
            if grund in ("keyInvalid",) or "API key not valid" in meldung:
                print("\n[!] Der API-Key ist ungueltig. Pruefe api_key.txt.")
                sys.exit(1)
            if grund in ("accessNotConfigured", "SERVICE_DISABLED") or "has not been used" in meldung:
                print("\n[!] Die 'YouTube Data API v3' ist in deinem Google-Projekt nicht aktiviert.")
                print("    Siehe ANLEITUNG.txt, Schritt 2.")
                sys.exit(1)
            if fehler.code in (403, 429, 500, 502, 503) and versuch < 3:
                time.sleep(2 ** versuch * 2)
                continue
            print(f"\n[!] YouTube-Fehler {fehler.code} ({grund}): {meldung}")
            raise
        except urllib.error.URLError as fehler:
            if versuch < 3:
                time.sleep(3)
                continue
            print(f"\n[!] Keine Verbindung zu YouTube: {fehler.reason}")
            raise


# ------------------------------- Die 3 Schritte -------------------------------

def schritt_suchen(status, offen):
    print("\n1) Suche auf YouTube ...")
    aufrufe = 0
    alle = [f"{b}|{s}" for b in SUCHBEGRIFFE for s in SORTIERUNGEN]
    if all(status["seiten"].get(k) == "FERTIG" for k in alle):
        print("   Alle Suchbegriffe sind ausgeschoepft. Ergaenze neue SUCHBEGRIFFE")
        print("   oben im Skript, dann findet es wieder neue Videos.")
        return
    for begriff in SUCHBEGRIFFE:
        for sortierung in SORTIERUNGEN:
            schluessel = f"{begriff}|{sortierung}"
            token = status["seiten"].get(schluessel, "")
            if token == "FERTIG":
                continue
            for _ in range(SEITEN_PRO_SUCHE):
                if aufrufe >= MAX_SUCHAUFRUFE:
                    print(f"   Limit von {MAX_SUCHAUFRUFE} Suchen fuer diesen Lauf erreicht.")
                    return
                parameter = dict(part="snippet", q=begriff, type="video", videoDuration="short",
                                 maxResults=50, order=sortierung, relevanceLanguage="en")
                if token:
                    parameter["pageToken"] = token
                ergebnis = api("search", **parameter)
                aufrufe += 1
                neu = 0
                for eintrag in ergebnis.get("items", []):
                    vid = eintrag.get("id", {}).get("videoId")
                    sn = eintrag.get("snippet", {})
                    titel = html.unescape(sn.get("title", ""))
                    if vid and passt(titel) and vid not in offen and vid not in IGNORIERT:
                        offen[vid] = {"kanal_id": sn.get("channelId", ""), "quelle": "suche"}
                        neu += 1
                print(f"   '{begriff}' ({sortierung}): {neu} neue Treffer")
                token = ergebnis.get("nextPageToken")
                if not token:
                    status["seiten"][schluessel] = "FERTIG"
                    break
                status["seiten"][schluessel] = token


def schritt_kanaele(status, offen, ergebnisse):
    if not KANAELE_DURCHSUCHEN:
        return
    treffer = Counter()
    for vid, info in list(offen.items()) + [(v, {"kanal_id": e["kanal_id"]}) for v, e in ergebnisse.items()]:
        if info.get("kanal_id"):
            treffer[info["kanal_id"]] += 1
    fertig = set(status["kanaele_fertig"])
    kanaele = [k for k, n in treffer.most_common() if n >= MIN_TREFFER_PRO_KANAL and k not in fertig]
    kanaele = kanaele[:MAX_KANAELE_PRO_LAUF]
    if not kanaele:
        return
    print(f"\n2) Durchsuche {len(kanaele)} Kanaele, die solche Videos machen ...")
    for nr, kanal_id in enumerate(kanaele, 1):
        playlist = "UU" + kanal_id[2:]  # Upload-Playlist eines Kanals
        token, gesehen, neu = "", 0, 0
        try:
            while gesehen < MAX_VIDEOS_PRO_KANAL:
                parameter = dict(part="snippet", playlistId=playlist, maxResults=50)
                if token:
                    parameter["pageToken"] = token
                ergebnis = api("playlistItems", **parameter)
                for eintrag in ergebnis.get("items", []):
                    sn = eintrag.get("snippet", {})
                    vid = sn.get("resourceId", {}).get("videoId")
                    gesehen += 1
                    if (vid and passt(sn.get("title", "")) and vid not in offen
                            and vid not in ergebnisse and vid not in IGNORIERT):
                        offen[vid] = {"kanal_id": kanal_id, "quelle": "kanal"}
                        neu += 1
                token = ergebnis.get("nextPageToken")
                if not token:
                    break
        except NichtGefunden:
            pass
        status["kanaele_fertig"].append(kanal_id)
        print(f"   Kanal {nr}/{len(kanaele)}: {gesehen} Videos angeschaut, {neu} neue Ideen")


def schritt_details(status, offen, ergebnisse):
    for v in [v for v in offen if v in ergebnisse or v in IGNORIERT]:
        offen.pop(v)
    ids = list(offen)
    if not ids:
        return
    print(f"\n3) Hole Aufrufe und Likes fuer {len(ids)} Videos ...")
    ignoriert = IGNORIERT
    for start in range(0, len(ids), 50):
        stapel = ids[start:start + 50]
        ergebnis = api("videos", part="snippet,statistics,contentDetails", id=",".join(stapel))
        gefunden = set()
        for v in ergebnis.get("items", []):
            vid = v["id"]
            gefunden.add(vid)
            sn, st = v.get("snippet", {}), v.get("statistics", {})
            titel = sn.get("title", "")
            dauer = dauer_in_sekunden(v.get("contentDetails", {}).get("duration"))
            if dauer > MAX_DAUER_SEKUNDEN or not passt(titel):
                ignoriert.add(vid)
                continue
            idee, einleitung = zerlege_titel(titel)
            ergebnisse[vid] = {
                "titel": titel,
                "idee": idee,
                "einleitung": einleitung,
                "kanal": sn.get("channelTitle", ""),
                "kanal_id": sn.get("channelId", ""),
                "aufrufe": int(st.get("viewCount", 0)),
                "likes": int(st.get("likeCount", 0)),
                "kommentare": int(st.get("commentCount", 0)),
                "sekunden": dauer,
                "datum": sn.get("publishedAt", "")[:10],
                "link": f"https://www.youtube.com/shorts/{vid}",
            }
        for vid in stapel:
            offen.pop(vid, None)  # geloeschte/private Videos fallen einfach weg
        print(f"   {min(start + 50, len(ids))}/{len(ids)} fertig")
    status["ignoriert"] = sorted(ignoriert)


# --------------------------------- Ausgabe ---------------------------------

def beste_ideen(ergebnisse):
    """Gleiche Ideen zusammenfassen und die mit den meisten Aufrufen behalten."""
    beste, anzahl = {}, Counter()
    for vid, e in ergebnisse.items():
        k = normal(e["idee"])
        anzahl[k] += 1
        if k not in beste or e["aufrufe"] > beste[k]["aufrufe"]:
            beste[k] = dict(e, id=vid)
    liste = sorted(beste.values(), key=lambda e: e["aufrufe"], reverse=True)
    for e in liste:
        e["mal"] = anzahl[normal(e["idee"])]
    return liste


def schreibe_csv(liste):
    with open(CSV_DATEI, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Idee", "Einleitung", "Original-Titel", "Aufrufe", "Likes", "Kommentare",
                    "Kanal", "Datum", "Sekunden", "Wie oft gefunden", "Link"])
        for e in liste:
            w.writerow([e["idee"], e["einleitung"], e["titel"], e["aufrufe"], e["likes"],
                        e["kommentare"], e["kanal"], e["datum"], e["sekunden"], e["mal"], e["link"]])


def tabelle(text):
    return text.replace("|", "\\|").replace("\n", " ")


def schreibe_notiz(liste, ergebnisse):
    jetzt = datetime.now().strftime("%d.%m.%Y %H:%M")
    kanaele = len({e["kanal_id"] for e in ergebnisse.values()})
    einleitungen = Counter(e["einleitung"].upper() for e in ergebnisse.values() if e["einleitung"])

    z = [
        "# Scraped Roblox-Ideen",
        "",
        f"Automatisch gesammelt mit dem Roblox-Ideen-Scraper. Zuletzt aktualisiert: {jetzt}",
        f"**{zahl(len(liste))} Ideen** aus **{zahl(kanaele)} Kanaelen**, sortiert nach Aufrufen.",
        "Passt zu [[roblox video ideas]] und [[hook bank]].",
        "",
        "> [!info] So liest du die Tabelle",
        "> **Idee** = der Titel ohne Hashtags und Emojis. **Einleitung** = was vor",
        '> "In this town" steht (z. B. ein Ruf wie "HUSS HUSS HUSS!"). **×** = wie viele Videos',
        "> dieselbe Idee hatten.",
        "",
    ]
    if einleitungen:
        z += ["## 📣 Beliebteste Einleitungen", ""]
        z += [f"- **{tabelle(t)}** ({n}×)" for t, n in einleitungen.most_common(20)]
        z.append("")
    z += [
        "## 🎬 Alle Ideen",
        "",
        "| # | Idee | Einleitung | Aufrufe | Likes | × | Kanal | Video |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for nr, e in enumerate(liste[:MAX_ZEILEN_IN_NOTIZ], 1):
        z.append(f"| {nr} | {tabelle(e['idee'])} | {tabelle(e['einleitung'])} | "
                 f"{kurz_zahl(e['aufrufe'])} | {kurz_zahl(e['likes'])} | {e['mal']} | "
                 f"{tabelle(e['kanal'])} | [▶]({e['link']}) |")
    if len(liste) > MAX_ZEILEN_IN_NOTIZ:
        z += ["", f"*... und {zahl(len(liste) - MAX_ZEILEN_IN_NOTIZ)} weitere in ergebnisse.csv*"]

    ziel_ordner = Path(VAULT_ORDNER) if VAULT_ORDNER else ORDNER
    if not ziel_ordner.is_dir():
        print(f"\n[!] Vault-Ordner nicht gefunden: {VAULT_ORDNER}")
        print("    Die Notiz wird stattdessen neben dem Skript gespeichert.")
        ziel_ordner = ORDNER
    ziel = ziel_ordner / NOTIZ_NAME
    ziel.write_text("\n".join(z) + "\n", encoding="utf-8")
    return ziel


# ---------------------------------- Start ----------------------------------

def main():
    global API_KEY
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

    print("=== Roblox-Ideen-Scraper ===")
    API_KEY = lies_api_key()
    DATEN.mkdir(exist_ok=True)
    status = lade_json(STATUS_DATEI, {})
    status.setdefault("seiten", {})
    status.setdefault("kanaele_fertig", [])
    IGNORIERT.update(status.setdefault("ignoriert", []))
    offen = status.setdefault("offen", {})
    ergebnisse = lade_json(ERGEBNIS_DATEI, {})
    vorher = len(ergebnisse)

    try:
        schritt_suchen(status, offen)
        schritt_details(status, offen, ergebnisse)
        schritt_kanaele(status, offen, ergebnisse)
        schritt_details(status, offen, ergebnisse)
        print("\nFertig fuer heute.")
    except TageslimitErreicht:
        print("\n[i] Das Tageslimit von Google ist erreicht. Alles ist gespeichert.")
        print("    Starte das Skript morgen einfach nochmal, dann geht es weiter.")
    except KeyboardInterrupt:
        print("\n[i] Abgebrochen. Alles bisherige ist gespeichert.")
    finally:
        speichere_json(STATUS_DATEI, status)
        speichere_json(ERGEBNIS_DATEI, ergebnisse)

    liste = beste_ideen(ergebnisse)
    schreibe_csv(liste)
    ziel = schreibe_notiz(liste, ergebnisse)
    print(f"\nNeue Videos in diesem Lauf: {zahl(len(ergebnisse) - vorher)}")
    print(f"Ideen insgesamt (ohne Doppelte): {zahl(len(liste))}")
    print(f"API-Aufrufe: {dict(zaehler)}")
    print(f"Notiz:  {ziel}")
    print(f"Tabelle: {CSV_DATEI}")


if __name__ == "__main__":
    main()
