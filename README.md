# Roblox-Ideen-Scraper

Sammelt die Titel von Roblox-Story-Shorts auf YouTube ("In this town everybody ...",
"In this world ...") mit Aufrufen und Likes. Das Ergebnis landet als Markdown-Notiz
(z. B. in einem Obsidian-Vault) und als `ergebnisse.csv`.

## Zwei Varianten

| Start | Skript | Braucht | Liefert |
|---|---|---|---|
| `starten.bat` | `roblox_ideen_scraper_ytdlp.py` | nur Python (wird bei Bedarf per winget installiert) + yt-dlp | Titel, Aufrufe |
| `start.bat` | `roblox_ideen_scraper.py` | kostenlosen YouTube-Data-API-v3-Key | Titel, Aufrufe, Likes, Kommentare |

Beide machen beim nächsten Start dort weiter, wo der letzte Lauf aufgehört hat
(Status im Ordner `daten/`). Doppelte Ideen werden zusammengefasst.

## Einrichtung

1. Python 3 installieren (oder einfach `starten.bat` ausführen).
2. Nur für die API-Variante: `api_key.example.txt` nach `api_key.txt` kopieren und den Key eintragen
   (oder die Umgebungsvariable `YT_API_KEY` setzen).
3. In `roblox_ideen_scraper.py` oben unter EINSTELLUNGEN `VAULT_ORDNER` auf deinen
   Obsidian-Vault setzen. Leer = Notiz wird neben dem Skript gespeichert.

Ausführliche Schritt-für-Schritt-Anleitung: [ANLEITUNG.txt](ANLEITUNG.txt)

```
python roblox_ideen_scraper.py                     # API-Variante
python roblox_ideen_scraper_ytdlp.py --minuten 15  # ohne API-Key
```
