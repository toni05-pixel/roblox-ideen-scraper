#!/usr/bin/env python3
"""
Roblox-Ideen-Scraper, Version OHNE API-Key (mit yt-dlp)
=======================================================
Sucht auf YouTube nach Roblox-Story-Shorts ("In this town ...") und durchsucht
danach die Shorts-Seiten der Kanaele, die solche Videos machen. Laeuft so viele
Minuten wie angegeben, speichert laufend und schreibt am Ende die Notiz
"scraped roblox ideen" in deinen Obsidian-Vault.

Start:  starten.bat   (oder:  python roblox_ideen_scraper_ytdlp.py --minuten 15)

Einstellungen (Vault-Ordner, Suchbegriffe, Muster) stehen in roblox_ideen_scraper.py.
"""

import argparse
import random
import sys
import time
import urllib.parse
from collections import Counter
from datetime import datetime

import roblox_ideen_scraper as basis

try:
    from yt_dlp import YoutubeDL
except ImportError:
    print("[!] yt-dlp fehlt. Bitte starten.bat benutzen, das installiert es automatisch.")
    sys.exit(1)

SUCHERGEBNISSE_PRO_BEGRIFF = 300
SHORTS_FILTER = "EgIYAQ%3D%3D"   # YouTube-Filter "unter 4 Minuten"
PAUSE_SEKUNDEN = (2, 5)          # kurze Pausen, damit YouTube nicht bremst

STATUS_DATEI = basis.DATEN / "status_ytdlp.json"
LOG_DATEI = basis.DATEN / "log.txt"


def log(text):
    zeile = f"[{datetime.now():%H:%M:%S}] {text}"
    print(zeile, flush=True)
    basis.DATEN.mkdir(exist_ok=True)
    with open(LOG_DATEI, "a", encoding="utf-8") as f:
        f.write(zeile + "\n")


def pause():
    time.sleep(random.uniform(*PAUSE_SEKUNDEN))


def hole_liste(url, maximal):
    """Liest eine YouTube-Liste (Suche oder Kanal-Shorts), ohne etwas herunterzuladen."""
    optionen = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": "in_playlist",
        "playlistend": maximal,
        "ignoreerrors": True,
    }
    try:
        with YoutubeDL(optionen) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as fehler:  # yt-dlp wirft viele verschiedene Fehler
        log(f"   Fehler bei {url}: {str(fehler)[:150]}")
        return []
    eintraege = []
    for e in (info or {}).get("entries") or []:
        if not e:
            continue
        if e.get("entries"):  # verschachtelte Liste, z. B. ein Shorts-Regal
            eintraege.extend(x for x in e["entries"] if x)
        else:
            eintraege.append(e)
    return eintraege


def video_details(video_id):
    """Holt die Infos zu einem einzelnen Video (nur als Notloesung fuer fehlende Kanaldaten)."""
    try:
        with YoutubeDL({"quiet": True, "no_warnings": True, "skip_download": True}) as ydl:
            return ydl.extract_info(f"https://www.youtube.com/shorts/{video_id}", download=False) or {}
    except Exception:
        return {}


def kanal_schluessel(e):
    """Gibt (schluessel, shorts_url, name) fuer den Kanal eines Eintrags zurueck."""
    cid = e.get("channel_id") or ""
    name = e.get("channel") or e.get("uploader") or ""
    if cid.startswith("UC"):
        return cid, f"https://www.youtube.com/channel/{cid}/shorts", name
    url = e.get("channel_url") or e.get("uploader_url") or ""
    if url.startswith("http"):
        return url.rstrip("/"), url.rstrip("/") + "/shorts", name
    return "", "", name


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--minuten", type=float, default=15)
    args = parser.parse_args()
    ende = time.time() + args.minuten * 60

    def zeit_um():
        return time.time() >= ende

    log(f"=== Roblox-Ideen-Scraper (ohne API-Key) startet, Laufzeit {args.minuten:g} Minuten ===")
    status = basis.lade_json(STATUS_DATEI, {})
    status.setdefault("suchen_fertig", [])
    status.setdefault("kanaele_fertig", [])
    kanaele = status.setdefault("kanaele", {})  # schluessel -> {"url", "name"}
    ergebnisse = basis.lade_json(basis.ERGEBNIS_DATEI, {})
    vorher = len(ergebnisse)

    def aufnehmen(e, kanal=None):
        vid, titel = e.get("id"), e.get("title") or ""
        if not vid or not basis.passt(titel):
            return False
        dauer = e.get("duration")
        if dauer and dauer > basis.MAX_DAUER_SEKUNDEN:
            return False
        if kanal is None:
            kanal = kanal_schluessel(e)
        schluessel, url, name = kanal
        if schluessel and schluessel not in kanaele:
            kanaele[schluessel] = {"url": url, "name": name}
        aufrufe = int(e.get("view_count") or 0)
        if vid in ergebnisse:
            ergebnisse[vid]["aufrufe"] = max(ergebnisse[vid]["aufrufe"], aufrufe)
            return False
        idee, einleitung = basis.zerlege_titel(titel)
        ergebnisse[vid] = {
            "titel": titel, "idee": idee, "einleitung": einleitung,
            "kanal": name, "kanal_id": schluessel,
            "aufrufe": aufrufe, "likes": None, "kommentare": None,
            "sekunden": int(dauer or 0), "datum": "",
            "link": f"https://www.youtube.com/shorts/{vid}",
        }
        return True

    def speichern():
        basis.speichere_json(STATUS_DATEI, status)
        basis.speichere_json(basis.ERGEBNIS_DATEI, ergebnisse)

    try:
        # 1) Suchen
        log("1) Suche auf YouTube ...")
        ohne_kanal = []
        for begriff in basis.SUCHBEGRIFFE:
            if zeit_um():
                break
            if begriff in status["suchen_fertig"]:
                continue
            url = ("https://www.youtube.com/results?search_query="
                   + urllib.parse.quote_plus(begriff) + "&sp=" + SHORTS_FILTER)
            eintraege = hole_liste(url, SUCHERGEBNISSE_PRO_BEGRIFF)
            neu = 0
            for e in eintraege:
                if aufnehmen(e):
                    neu += 1
                    if not kanal_schluessel(e)[0]:
                        ohne_kanal.append(e["id"])
            log(f"   '{begriff}': {len(eintraege)} Videos angeschaut, {neu} neue Ideen")
            status["suchen_fertig"].append(begriff)
            speichern()
            pause()

        # Notloesung: Wenn die Suche keine Kanaldaten liefert, bei ein paar Videos nachschauen
        if not zeit_um() and len(kanaele) < 3 and ohne_kanal:
            log("   Hole Kanal-Infos fuer einige Videos ...")
            beste = sorted(ohne_kanal, key=lambda v: ergebnisse[v]["aufrufe"], reverse=True)[:25]
            for vid in beste:
                if zeit_um():
                    break
                d = video_details(vid)
                schluessel, url, name = kanal_schluessel(d)
                if schluessel:
                    kanaele.setdefault(schluessel, {"url": url, "name": name})
                    ergebnisse[vid].update(kanal=name, kanal_id=schluessel)
                    if d.get("like_count") is not None:
                        ergebnisse[vid]["likes"] = int(d["like_count"])
                pause()
            speichern()

        # 2) Kanaele durchsuchen (die mit den meisten Treffern zuerst)
        log("2) Durchsuche Kanaele, die solche Videos machen ...")
        while not zeit_um():
            treffer = Counter(e["kanal_id"] for e in ergebnisse.values() if e.get("kanal_id"))
            offen = [k for k, n in treffer.most_common()
                     if n >= basis.MIN_TREFFER_PRO_KANAL and k not in status["kanaele_fertig"]
                     and k in kanaele]
            if not offen:
                offen = [k for k, _ in treffer.most_common()
                         if k not in status["kanaele_fertig"] and k in kanaele][:5]
            if not offen:
                log("   Keine weiteren Kanaele zum Durchsuchen.")
                break
            for schluessel in offen:
                if zeit_um():
                    break
                k = kanaele[schluessel]
                eintraege = hole_liste(k["url"], basis.MAX_VIDEOS_PRO_KANAL)
                neu = sum(aufnehmen(e, (schluessel, k["url"], k["name"])) for e in eintraege)
                status["kanaele_fertig"].append(schluessel)
                log(f"   Kanal '{k['name'] or schluessel}': {len(eintraege)} Shorts, {neu} neue Ideen "
                    f"(insgesamt {len(ergebnisse)})")
                speichern()
                pause()

        if zeit_um():
            log("Die Zeit ist um.")
    except KeyboardInterrupt:
        log("Abgebrochen.")
    finally:
        speichern()

    liste = basis.beste_ideen(ergebnisse)
    basis.schreibe_csv(liste)
    ziel = basis.schreibe_notiz(liste, ergebnisse)
    log(f"Neue Videos in diesem Lauf: {basis.zahl(len(ergebnisse) - vorher)}")
    log(f"Ideen insgesamt (ohne Doppelte): {basis.zahl(len(liste))}")
    log(f"Notiz gespeichert: {ziel}")
    log("=== FERTIG ===")


if __name__ == "__main__":
    main()
