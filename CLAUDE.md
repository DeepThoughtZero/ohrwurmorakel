# CLAUDE.md – Arbeitsweise im Projekt Ohrwurm-Orakel

> **Wichtigste Regel: Commit und Push immer direkt auf `main`.**

## Git-Workflow (verbindlich)

Nach **jeder** Änderung – insbesondere bei allen merklichen Änderungen (Features, Fixes, UI-Anpassungen, Playlist-Updates) – immer direkt committen und auf `main` pushen:

```bash
git add -A
git commit -m "Kurze, beschreibende Commit-Message auf Deutsch"
git push origin main
```

- Direkt auf `main` arbeiten – keine Feature-Branches, keine Pull Requests.
- Nicht nachfragen, ob committet/gepusht werden soll: `add` → `commit` → `push` gehört zu jeder erledigten Aufgabe.
- Commit-Messages auf Deutsch, kurz und aussagekräftig (Stil der bisherigen History).

## Projekt-Überblick

- Musik-Quiz als Single-Page-App, gehostet über GitHub Pages:
  https://deepthoughtzero.github.io/ohrwurmorakel/
- Alles steckt in **`index.html`** – kein Build, keine Abhängigkeiten:
  1. `<style>`: Design-Tokens (`:root`) und alle Komponenten (Bühne, Plattenspieler, Antwort-Tafeln, Buttons, Panel, Modals)
  2. Markup: Header, Spielbereich (`.game`), Einstellungs-Panel mit Tabs (Playlists / Optionen / Verlauf), Modals
  3. `<script>` mit den eingebetteten Playlists (`PLAYLISTS`)
  4. `<script>` mit der Spiellogik (YouTube IFrame API, Timer, Auflösung, Effekte)
- Externe Ressourcen: YouTube IFrame API, Google Fonts (Poppins, Unbounded).
- `material/`: Jahreskärtchen (PDF) und Vorschaubilder fürs README.

## Playlists pflegen

```js
PLAYLISTS.push({
    name: "Anzeigename",
    id: "eindeutige-id",
    songs: [
        { id: '<YouTube-Video-ID>', title: 'Interpret - Titel', year: 1985 },
    ]
});
```

- `title` immer im Format `Interpret - Titel` – die Antwort-Tafeln trennen am ersten ` - `.
- Für neue Playlists ein passendes Emoji in `PLAYLIST_ICONS` (Spiellogik-Script) eintragen, sonst wird 🎵 verwendet.

## Testen

- Lokal über einen Webserver öffnen (YouTube funktioniert nicht über `file://` → **Fehlercode 153** wegen fehlendem `Referer`):
  `python3 -m http.server 8000` → http://localhost:8000 (falls Port `8000` belegt ist, z. B. `python3 -m http.server 8088` → http://localhost:8088).
- Kurz prüfen: Desktop- und Handy-Breite, Abspielen → Auflösen → Nächster Song, Timer, Playlist-Auswahl, Tastenkürzel.

## YouTube-Links prüfen und reparieren

- `python3 tools/validate_playlists.py` – Offline-Prüfung ohne Netzwerkzugriff: JS-Syntax (`node --check`), Laufzeit-Auswertung von `PLAYLISTS` und `PLAYLIST_ICONS` in Node, Parität zu `check_youtube_links.parse_songs()`, Schema (11-stellige Video-ID, `Interpret - Titel`, Integer-Jahr), Duplikate und Cross-Playlist-Kollisionen. Bei neuen Playlists die Konstanten `EXPECTED_PLAYLIST_COUNT` und `NEW_PLAYLISTS` in der Datei aktualisieren.
- `python3 tools/check_youtube_links.py` – fragt pro Video den oEmbed-Endpunkt ab (gedrosselt, mit Cache in `tools/.youtube-check-cache.json`, abbrechbar und fortsetzbar) und meldet gelöschte/nicht einbettbare Videos, unpassende Titel und gleiche Video-IDs für verschiedene Songs. Bericht: `tools/youtube-check-report.md`. Optionen: `--playlist <id>`, `--via noembed`, `--delay`, `--limit`, `--suggest` (Ersatzvorschläge per yt-dlp).
- `python3 tools/find_replacements.py --playlist <id> [--apply]` – sucht per `yt-dlp` automatisch nach funktionierenden und einbettbaren Ersatz-Videos für alle als FEHLT oder KEIN_EMBED gemeldeten Songs einer Playlist und kann diese direkt in `index.html` übertragen.

## Workflow: Neue Künstler-Playlist hinzufügen (Orientierung)

Bewährter Ablauf (zuletzt umgesetzt für Foo Fighters, DJ BoBo und Queen):

1. **Songliste kuratieren (Qualität vor Menge)**
   - Zielgröße ~50 bekannte Chart-Singles / Signature-Tracks; bei Künstlern mit weniger echten Hits lieber kleiner halten (z. B. 25–35 wie *DJ BoBo* mit 31) statt mit obskuren Fülltiteln auffüllen.
   - Eindeutige Studio-Originaltitel bevorzugen – keine Live-Versionen, Remixe, Medleys oder Duplikate desselben Basis-Titels (z. B. mit Klammerzusatz).
   - Nach Album/Ära chronologisch mit Kommentarzeilen gruppieren (`// --- ALBUM (JAHR) ---`).
   - `title` exakt als `Interpret - Titel` (Apostrophe in JS-Single-Quotes als `\'` escapen), `year` als Original-Erscheinungsjahr (Integer).
   - Bereits genutzte Video-IDs für *denselben* Song in anderen Playlists sind erlaubt; dieselbe Video-ID für *verschiedene* Songs ist ein Fehler.

2. **YouTube-IDs anonym & schonend verifizieren**
   - **Keine Cookies, kein Google-Login, kein API-Key** verwenden (alle Checks laufen rein öffentlich).
   - Pausen von `check_youtube_links.py` respektieren (Standard `--delay 2.0`, optional `--via noembed` zur IP-Schonung); keine unnötigen hochfrequenten Parallel-Abfragen.
   - **Cache-Hinweis:** `check_youtube_links.py --playlist <id> --recheck` ersetzt `tools/.youtube-check-cache.json` durch das Ergebnis dieser Teilmenge. Wenn der bestehende Gesamt-Cache erhalten bleiben soll, `--recheck` weglassen oder einen separaten `--cache <datei>` nutzen.
   - Pro neuer Playlist prüfen: `python3 tools/check_youtube_links.py --playlist <id>` → **100 % `OK`** (kein `FEHLT`, `KEIN_EMBED`, `VERDACHT`, `FEHLER`).
   - Optional zusätzlich per `yt-dlp --no-check-certificates -J` (ohne Cookies) auf echte Einbettbarkeit und Qualität prüfen: `playable_in_embed: true`, `availability: "public"`, `age_limit < 18`, nicht live, sinnvolle Dauer (`>= 60 s`).
   - Defekte/unpassende Treffer mit `python3 tools/find_replacements.py --playlist <id> [--apply]` ersetzen und erneut per oEmbed prüfen.

3. **In `index.html` einbauen**
   - Neuen `PLAYLISTS.push({ name: "...", id: "...", songs: [...] })`-Block im ersten `<script>`-Block ergänzen (bestehende Playlists unverändert lassen).
   - Passendes Emoji in `PLAYLIST_ICONS` (zweites `<script>`) eintragen – Komma am vorherigen Eintrag nicht vergessen!

4. **Abschluss-Checks vor dem Push**
   - `EXPECTED_PLAYLIST_COUNT` und `NEW_PLAYLISTS` in `tools/validate_playlists.py` aktualisieren und `python3 tools/validate_playlists.py` ausführen (Exit `0`).
   - Offline-Duplikatprüfung über alle Playlists: `python3 tools/check_youtube_links.py --limit 0` (keine neuen Kollisionen neben der bekannten Basis `Urw-iutHw5E`).
   - Lokal über einen freien HTTP-Port testen (z. B. `python3 -m http.server 8088` → `http://localhost:8088`, nicht `file://`): Buttons, Emoji, Song-Zähler, `localStorage`-Persistenz sowie Abspielen → Auflösen → Nächster Song.

5. **Commit und Push direkt auf `main` (für GitHub Pages)**
   - Erst nach dem Push sind neue Playlists auf https://deepthoughtzero.github.io/ohrwurmorakel/ live (ca. 1–2 min Deploy-Zeit, ggf. `Strg+F5`).
   - Cache/Report (`tools/.youtube-check-cache.json`, `tools/youtube-check-report.md`) und `__pycache__/` werden per `.gitignore` automatisch ausgeschlossen.
   - Beispiel:
     ```bash
     git add -A
     git commit -m "Neue Playlists: <Künstler> (<N> Songs)"
     git push origin main
     ```

