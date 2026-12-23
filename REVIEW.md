# Code-Review Ohrwurm-Orakel

Stand: 23.12.2026 · geprüfter Commit: `6fde1e7` · Umfang: `index.html`, `tools/*.py`, Playlist-Daten, `material/`, README und Lizenz

## Fazit

Das Spiel ist in gutem Zustand: Der normale Ablauf (Abspielen → Auflösen → Nächster Song) funktioniert fehlerfrei, das Layout kommt mit den längsten Titeln gut zurecht, und die Daten sind formal sauber. Die Schwächen liegen in den Randfällen: langsames Netz, defekte Videos und Einstellungen, die mitten im Song geändert werden. Dort kann das Spiel einen anderen Song abspielen, als es auflöst.

**Diese fünf Punkte zuerst beheben:**

1. [A1](#a1) – „Nächster Song“ vor dem Laden des Players: Es läuft Song 1, aufgelöst wird Song 2.
2. [A2](#a2) – Ein defektes Video startet den Folgesong ungefragt oder überschreibt die Auflösung.
3. [A3](#a3) – Der Lied-Timer läuft schon während Werbung und Ladezeit.
4. [A4](#a4) – Abgeschaltete Timer laufen weiter und beenden trotzdem die Runde.
5. [D1](#d1) – Auf den Jahreskärtchen fehlen 1955 und 1969, dafür steht 1979 auf der falschen Seite.

> **Update 23.12.2026:** A1 bis A10, B1 bis B10 und W1 sind behoben. Die Befunde unten beschreiben den Stand *vor* der Korrektur, auch die Zeilennummern beziehen sich auf `6fde1e7`. Geprüft mit 59 Browser-Szenarien und nachgebauter YouTube-API, dazu ein Durchlauf mit dem echten Player bis zum Puffern. Offen: Tests mit hörbarer Musik, mit Werbung (A3) und auf echten Geräten.

## So wurde geprüft

| Methode | Umfang |
|---|---|
| Code gelesen | `index.html` (HTML, CSS, JS) und alle drei Python-Werkzeuge vollständig |
| Browsertest | Chromium mit nachgebauter YouTube-API, um Ladezeiten und Fehler gezielt auszulösen |
| Echte YouTube-API | Player-Start, `title`-Attribut und Fehlercodes gegengeprüft |
| Daten | Alle 1002 Einträge auf Duplikate, Schreibweisen und widersprüchliche Jahre ausgewertet |
| Werkzeuge | `validate_playlists.py` ausgeführt, Fehlerfälle (HTTP 500, 429, kaputte Antwort) simuliert |
| Links | siehe [Abschnitt C](#c-youtube-links) |

Kennzeichnung: **✔ nachgestellt** = im Test beobachtet · **Code** = aus dem Code abgeleitet · **Prüfen** = Verdacht, bitte gegenprüfen.
Nicht getestet: Safari/iOS, Firefox, echte Geräte und echte Musikwiedergabe.

---

## A. Spiellogik – ✅ behoben

So verhält sich das Spiel jetzt an den Stellen, an denen es mehrere Möglichkeiten gab:

- **Defekte Videos (A2):** Nach 5 Fehlern in Folge hält das Spiel an und bietet einen neuen Versuch an.
- **Dubletten (A8):** Gleicher Interpret und Titel zählen als ein Song, Klammerzusätze werden ignoriert. Mit „Alle“ sind es 907 statt 1002 Songs. Die Karte „SWR1 1–100“ nennt weiter 100 Songs, im Topf liegen 99.
- **Playlist-Wechsel (A9):** Gespieltes bleibt gespielt, ein laufender Song läuft weiter. „Keine“ beendet die Runde und beginnt von vorn.
- **Topf leer (A9):** „Abspielen“ mischt alles neu.
- **Auflösen ohne Anhören (A10):** Zeigt die Lösung, zählt aber nicht für Verlauf und Endstand.
- **Gesamt-Timer abgelaufen (A10):** „Ohne Timer weiterspielen“ zeigt „Freies Spiel“ statt eines roten 00:00.

### A1

**Falscher Song nach frühem „Nächster Song“** · Hoch · ✔ nachgestellt · `index.html:3885`, `3891`, `4739–4756`

`nextSong()` zählt `currentIndex` immer hoch, lädt das Video aber nur, wenn der Player bereit ist. Drückt jemand vorher `N`, erstellt die API den Player mit der alten Video-ID. Danach läuft Song 1, und die Tafeln zeigen Song 2. Das Fenster ist bei schnellem Netz unter einer Sekunde lang, bei langsamem Mobilfunk deutlich länger.

Verwandt: Wer in dieser Zeit eine Playlist umschaltet, löst ein zweites `new YT.Player(...)` auf demselben Element aus (`4057–4062`).

**Vorschlag:** `onReady` auswerten und das Laden an einer Stelle bündeln:

```js
let playerReady = false;

function loadCurrentSong({ autoplay = false } = {}) {
    const song = combinedPlaylist[currentIndex];
    if (!song || !playerReady) return;          // onReady holt das nach
    player[autoplay ? 'loadVideoById' : 'cueVideoById'](song.id);
}

// createPlayer() nur einmal aufrufen, in events:
// onReady: () => { playerReady = true; loadCurrentSong(); }
```

### A2

**Automatisches Überspringen hat drei Fehler** · Hoch · ✔ nachgestellt · `index.html:4102–4160`

| Situation | Beobachtet |
|---|---|
| Der nächste Song ist defekt, niemand hat „Abspielen“ gedrückt | Der übernächste Song startet von selbst, samt Timer |
| Auflösen innerhalb von 500 ms nach dem Überspringen | Der Status springt zurück auf „playing“, der Vorhang bleibt offen und zeigt die Lösung |
| Kein Video ist abspielbar (Firmennetz, YouTube-Störung) | Endlosschleife: im Nachbau 48 Songs in 5 Sekunden übersprungen, ohne Hinweis |

**Vorschlag:** Nur automatisch starten, wenn beim Fehler `gameState === 'playing'` galt. Den 500-ms-`setTimeout` streichen, denn `loadVideoById` startet selbst. Nach etwa 5 Fehlern in Folge anhalten und eine Meldung zeigen. Den Zähler bei `PLAYING` zurücksetzen.

### A3

**Lied-Timer startet mit dem Klick statt mit der Musik** · Hoch · ✔ nachgestellt · `index.html:4712–4718`, `3910`

Bei 3 Sekunden Ladezeit waren schon 2 Sekunden verbraucht, bevor ein Ton kam. Ohne YouTube Premium zählt auch die Werbung mit. Bei einem 5- oder 15-Sekunden-Timer kann die Zeit um sein, bevor der Song beginnt.

**Vorschlag:** Die Timer erst beim ersten `PLAYING` eines Songs in `onPlayerStateChange` starten und bei `BUFFERING` anhalten. Ob YouTube während der Werbung bereits `PLAYING` meldet, bitte einmal ohne Premium testen.

### A4

**Timer-Schalter wirken nicht auf laufende Timer** · Hoch · ✔ nachgestellt · `index.html:4676–4689`, `4591`

| Aktion während ein Song läuft | Beobachtet |
|---|---|
| Lied-Timer ausschalten | Der Song stoppt trotzdem: „Zeit um – wer weiß es?“ |
| Lied-Timer einschalten | Zeigt rot 00:00, läuft aber nicht |
| Gesamt-Timer ausschalten | Der Dialog „Zeit abgelaufen!“ erscheint trotzdem |
| Gesamt-Timer einschalten | Steht still bis zum nächsten „Abspielen“ |
| „Reset“ beim Gesamt-Timer | Bleibt stehen, obwohl der Song weiterläuft |

**Vorschlag:** In den `change`-Handlern beim Ausschalten `stopSongTimer()` bzw. `pauseGameTimer()` aufrufen und beim Einschalten sowie nach „Reset“ den Timer starten, wenn gerade ein Song läuft.

### A5

**Tastenkürzel sind nach einer Timer-Einstellung tot** · Mittel · ✔ nachgestellt · `index.html:4852`, `4888`

Nach einem Klick auf den Timer-Schalter behält dieser den Fokus. `P`, `A` und `N` reagieren dann nicht, und die Leertaste schaltet den Timer wieder um. Der Fokus wird bisher nur bei Buttons gelöst.

**Vorschlag:** Den Fokus auch bei Checkbox und Schieberegler nach Mausbedienung lösen und Buchstabenkürzel nur in Textfeldern sperren.

### A6

**Gehaltene Leertaste rast durch das Spiel** · Mittel · ✔ nachgestellt · `index.html:4841`

Neun Tastenwiederholungen haben drei Songs abgespielt, aufgelöst und weitergeschaltet.

**Vorschlag:** `if (e.repeat) return;` am Anfang des Handlers.

### A7

**Kein Hinweis, wenn YouTube nicht lädt** · Mittel · ✔ nachgestellt · `index.html:4702–4710`

Bei Werbeblocker, Firmennetz oder fehlendem Internet steht weiter „Drück auf Abspielen!“, und der Knopf tut nichts.

**Vorschlag:** `tag.onerror` und ein Timeout von etwa 8 Sekunden auswerten. Bis zum `onReady` „Player lädt …“ anzeigen, danach gegebenenfalls „YouTube ist nicht erreichbar“.

### A8

**Doppelte Songs in kombinierten Playlists** · Mittel · ✔ nachgestellt · `index.html:4036–4046`

Mit „Alle“ liegen 1002 Einträge im Topf, aber nur 957 verschiedene Videos. Nach Interpret und Titel sind es sogar 93 Wiederholungen. Der Songzähler ist entsprechend zu hoch.

**Vorschlag:** Beim Zusammenstellen nach normalisiertem `Interpret + Titel` entdoppeln, nicht nur nach Video-ID.

### A9

**Playlist-Klick verwirft die laufende Runde** · Mittel · ✔ nachgestellt · `index.html:4002–4015`

Jede Änderung mischt neu, springt auf Song 1 und bricht den laufenden Song ab. Schon gespielte Songs können sofort wiederkommen. Auch am Ende des Topfs beginnt dieselbe Reihenfolge ohne Hinweis von vorn (`4742`).

**Vorschlag:** Gespielte Songs in einem `Set` merken. Neue Playlists nur in den Rest einmischen, den aktuellen Song weiterlaufen lassen und am Ende „Alle Songs gespielt – neu mischen?“ zeigen.

### A10

**Kleinere Ungereimtheiten** · Niedrig

| Befund | Beleg | Vorschlag |
|---|---|---|
| Der Gesamt-Timer läuft weiter, wenn man ohne Auflösen auf „Nächster Song“ geht. Der Hilfetext sagt „läuft nur, solange gespielt wird“ (`4758`) | ✔ | `pauseGameTimer()` in `nextSong()` |
| `P` während des Songs setzt den Lied-Timer auf die volle Zeit zurück (`4712`) | ✔ | Im Zustand `playing` ignorieren oder als „Nochmal hören“ kennzeichnen |
| `P` nach dem Auflösen: Status „Hör genau hin …“ bei offenem Vorhang | ✔ | Eigener Zustand für erneutes Abspielen |
| `A` ohne Abspielen zählt als gelöster Song für Verlauf und Endstand (`4352`) | ✔ | Nur zählen, wenn der Song lief |
| Nach „Zeit abgelaufen“ → „Schließen“ läuft das Spiel mit rotem 00:00 weiter | ✔ | Freies Spiel klar anzeigen |
| `loadVideoById` + `stopVideo` lädt den Song unnötig an (`4750`) | Code | `cueVideoById` |
| Timer zählen Ticks statt Zeit und gehen in gedrosselten Tabs nach (`4516`, `4557`) | Code | Endzeitpunkt mit `performance.now()` speichern |
| Ungültige gespeicherte Daten (`playlists` kein Array) verhindern den Start der Playlist-Auswahl (`3994`) | ✔ | `Array.isArray` prüfen |
| Der Verlauf geht beim Neuladen verloren, „Leeren“ fragt nicht nach | Code | In `localStorage` sichern, Rückfrage ergänzen |

---

## B. Bedienung, Barrierefreiheit, Technik – ✅ behoben

Umsetzung, soweit sie vom Vorschlag abweicht oder darüber hinausgeht:

- **B2:** Alles Spielrelevante passt quer ab 568 × 320 auf den Bildschirm, auch mit beiden Timern. Dasselbe gilt jetzt für Laptops mit 1280 × 800, dort waren die Knöpfe mit Timern abgeschnitten.
- **B7:** Der Schalter steht im Tab „Timer“, der deshalb jetzt „Optionen“ heißt. Platte und Equalizer bewegen sich weiter, weil sie zeigen, dass Musik läuft.
- **B10:** Eigenes Vorschaubild `material/og-vorschau.jpg` (1200 × 630).
- **Zusätzlich:** Bei 320 px Breite war der Schriftzug „Ohrwurm-Orakel“ abgeschnitten, und in 54 Titeln fehlten bis zu 2 Pixel. Die erste Prüfung hatte das übersehen, weil sie ohne die Webschriften lief.

| Nr. | Prio | Befund | Beleg | Vorschlag |
|---|---|---|---|---|
| B1 | Mittel | **Spoiler für Screenreader und Tab-Taste:** YouTube schreibt den Songtitel in das `title`-Attribut des iframes. Es bleibt trotz Vorhang erreichbar | ✔ echte API | `#player-container iframe` bis zum Auflösen mit `inert` oder `aria-hidden` + `tabindex="-1"` versehen |
| B2 | Mittel | **Handy quer:** Bei 844 × 390 liegen die Spielknöpfe erst bei 507 px, also außerhalb des Bildschirms | ✔ | Ab `max-height: 500px` Bühne und Knöpfe nebeneinander setzen |
| B3 | Mittel | Dialoge halten den Tab-Fokus nicht fest, man landet in der Seite dahinter (`4810`) | ✔ | Natives `<dialog>` mit `showModal()` |
| B4 | Niedrig | Inaktive Spielknöpfe sind stark abgedunkelt und wirken gesperrt, obwohl sie klickbar sind | ✔ Screenshot | Weniger abdunkeln |
| B5 | Niedrig | Kleine Beschriftungen (`--ink-faint`) erreichen etwa 4,2 : 1 Kontrast, WCAG AA verlangt 4,5 : 1 | berechnet | Deckkraft auf etwa 0,55 erhöhen |
| B6 | Niedrig | Noten und Konfetti bewegen sich pro Bild statt pro Zeit und laufen bei 120 Hz doppelt so schnell (`4991`, `5094`) | Code | Zeitdifferenz aus `requestAnimationFrame` nutzen |
| B7 | Niedrig | Hintergrundanimation läuft dauerhaft und kostet Akku | Code | Schalter „Effekte reduzieren“ anbieten |
| B8 | Niedrig | Der Tooltip „Tippen zum Abspielen“ bleibt, während der Song läuft | Code | Mit dem Zustand wechseln |
| B9 | Niedrig | Hilfe: „der Vorhang fällt“ heißt Ende der Vorstellung, gemeint ist „öffnet sich“ (`2412`) | Text | Umformulieren |
| B10 | Niedrig | Keine Open-Graph-Angaben, geteilte Links haben keine Vorschau, obwohl das README mit Teilen wirbt | Code | `og:title`, `og:description`, `og:image` ergänzen |

### Wartbarkeit

- **W1 (✅ erledigt):** `originalPlaySong`, `originalRevealSong` und `originalNextSong` sind Hüllen aus einem früheren Umbau (`4702–4762`). Zusammenführen und Zustandswechsel über eine Funktion `setGameState()` leiten. Das verhindert A2 und A4 strukturell.
- **W2:** Toter Code: das Playlist-Polling (`3849–3870`; die Daten stehen im selben Dokument), die auskommentierte Playlist 1950–1974 (`3762–3792`) und `@keyframes toastIn` (`1795`).
- **W3:** Emojis könnten als `icon` direkt in der Playlist stehen. Dann entfällt der zweite Pflegeort `PLAYLIST_ICONS`.
- **W4:** `index.html` ist mit 57 KB (gzip) unkritisch. Eine Auslagerung der Playlists nach `playlists.js` würde Änderungen übersichtlicher machen, ist aber kein Muss.
- **W5:** Es gibt keine automatischen Tests. Ein GitHub-Action-Lauf von `validate_playlists.py` und ein kleiner Playwright-Test mit nachgebauter YouTube-API würden A1–A6 absichern.

---

## C. YouTube-Links

Alle 957 verschiedenen Videos wurden am 23.12.2026 per oEmbed abgefragt: **955 vorhanden, 2 fehlen.** Die Zeilennummern in diesem Abschnitt beziehen sich auf `6fde1e7`.

**✅ Ersetzt am 23.12.2026:**

| Zeile | Song | Problem | Neues Video |
|---|---|---|---|
| 2499 | The Eagles – Hotel California (unplugged) | Gelöscht | `C63xOnGshNM`, Jahr auf 1994 korrigiert |
| 2950 | Heino – Das Kufsteinlied | Gelöscht | `IAp7N9ia3Wk` |
| 3021 | Metallica – Master of puppets (*The 80s Special*) | Ganzes Album, beginnt mit „Battery“ | `6xjJ2XIbGRk`, offizielles Lyric-Video |
| 2830 | Bob Dylan – Like a rolling stone | Coverversion der Antar Blue Band | `IwOfCgkyEj0`, offizielles Audio |
| 2911 | Hoffmann & Hoffmann – Himbeereis zum Frühstück | Fassung von Mickie Krause | `N_2vSo-LLeU` |

**Bitte anhören:**

- Fan-Uploads statt Originalquelle: Led Zeppelin – Stairway to heaven (`2446`, Live-Mitschnitt), Blind Guardian – The bard's song (`2713`), Procol Harum – A whiter shade of pale (`2811`), Pur – Party Mix (`2938`)
- Andere Fassung: „Ich war noch niemals in New York“ als Medley von 2014 (Video `J1MD_-cXm-A`), „Warum hast du nicht nein gesagt“ als Club Mix (`2928`), „Rock Mi“ als Remix (`2953`)
- 79 Videos sind laut Titel Live-Aufnahmen. Applaus oder Ansagen können den Song vorab verraten, und das Jahr passt nicht immer zur Aufnahme.

Die übrigen Verdachtsmeldungen des Werkzeugs sind Fehlalarme durch Schreibweisen (S.T.S., OMD, Jeanny). Album- und Cover-Uploads stuft es dagegen als „OK“ ein. **Vorschlag:** Wörter wie „full album“, „cover“ und „medley“ im Videotitel zusätzlich melden.

- **oEmbed reicht als Prüfung nicht aus** · Mittel · **Prüfen:** Von 60 Videos (59 zufällig, dazu gezielt „Thunderstruck“) meldete der echte YouTube-Player bei 18 den Fehler 150. „Thunderstruck“ (`n_GFN3a0yj0`) gehört dazu, obwohl es laut oEmbed in Ordnung ist. Der Test lief von einem Server, den YouTube den USA zuordnet. Zwei der betroffenen Videos ließen sich beim direkten Aufruf laden. Ein späterer Wiederholungstest bestätigt das: Dasselbe Video meldete abwechselnd Fehler 150 und „OK“. Die Quote sagt also wenig über Deutschland aus.
- **Vorschlag:** Einen Prüfmodus bauen, der die Videos im echten Player lädt, und ihn einmal von einem deutschen Anschluss laufen lassen. Zusätzlich könnte das Spiel übersprungene Songs lokal merken und als Liste anzeigen.

---

## D. Inhalte und Material

### D1

**Jahreskärtchen sind fehlerhaft** · Hoch · ✔ PDF gesichtet · `material/Jahreskarten.pdf`

- Seite 1 (1950–1974): **1955 und 1969 fehlen**, eine Karte zeigt **1979**. 1960, 1963, 1970 und 1971 sind doppelt.
- Zehn Playlist-Einträge stammen aus 1969. Für sie gibt es beim „Timeline Battle“ keine Karte.
- Seite 2 und 3 sind vollständig, mit Doppelten bei 1983, 1995, 1999, 2013 und 2019.
- Das README nennt 1960 bis 2025, das PDF beginnt bei 1950. „La mer“ (1946) liegt vor beiden.
- 10,4 MB für drei Seiten, weil alles Bilder sind.

**Vorschlag:** Die Karten per HTML/CSS erzeugen und als PDF drucken. Das ist fehlerfrei, scharf und nur wenige KB groß.

### D2

**Widersprüche und Dubletten in den Playlists** · Mittel · ✔ ausgewertet

| Zeile | Befund |
|---|---|
| 2913 / 2917 | *Schlager*: „Major Tom“ und „Völlig losgelöst“ von Peter Schilling sind derselbe Song |
| 2473 / 2499 | *SWR1 1–100*: „Hotel California“ zweimal. Die Unplugged-Fassung ist von 1994, eingetragen war 1976 (✅ korrigiert). Im Topf landet nur noch die Originalfassung |
| 2556 / 2887 | „Ich war noch niemals in New York“: 1982 und 2001. **1982 ist richtig** |
| 3098 / 3150 | „Live is Life“: 1985 und 1984 |
| 2513 / 3132 | „Wackelkontakt“: 2024 und 2025 |

### D3

**Jahreszahl bei Coverversionen ist uneinheitlich** · Mittel · **Regel festlegen**

Mal zählt das Original, mal die gespielte Fassung. In einem Jahres-Quiz führt das zu Streit:

| Jahr des Originals eingetragen | Jahr der gespielten Fassung eingetragen |
|---|---|
| Disturbed – The sound of silence (1964) | Metallica – Turn the page (1998) |
| Metallica – Whiskey in the jar (1972) | Johnny Cash – Hurt (2002) |
| CYRIL – Stumblin' in (1978) | Jeff Buckley – Hallelujah (1994) |
| Joe Bonamassa & Beth Hart – I'd rather go blind (1968) | Guns N' Roses – Knockin' on heaven's door (1991) |
| Rod Stewart – Sailing (1972) | Westlife – You raise me up (2005) |

**Empfehlung:** Immer die gespielte Fassung, passend zum genannten Interpreten. Das betrifft auch Peter Maffay – Über sieben Brücken (`2595`, eingetragen 1978, Maffays Fassung ist von 1980).

### D4

**Verdächtige Jahreszahlen** · Niedrig · **Prüfen** (aus Fachwissen, nicht nachgeschlagen)

- `2979` Helene Fischer – Phänomen: 2013, vermutlich 2011
- `2976` Andrea Berg – Die Gefühle haben Schweigepflicht: 2008, vermutlich Mitte der 1990er
- `2788` Dropkick Murphys – Rose Tattoo: 2013, Single vermutlich 2012
- `2619` STS – Großvater: 1984, vermutlich 1985

### D5

**Schreibfehler auf den Antwort-Tafeln** · Niedrig · ✔

Fehlende Apostrophe: `3117` Kamakawiwo ole · `3125` Gigi D Agostino · `3142` Dont Cry for Me · `3153` Its True · `3157` Its My Life. Die Schreibweise derselben Titel schwankt außerdem zwischen Playlists („Take on me“ / „Live Is Life“).

---

## E. Python-Werkzeuge

| Nr. | Prio | Befund | Beleg | Vorschlag |
|---|---|---|---|---|
| E1 | Hoch | `find_replacements.py` übernimmt den ersten einbettbaren Treffer **ohne Titelprüfung**. Im Test wurde „Koch-Tutorial“ als Ersatz für Queen – Flash akzeptiert. Das dürfte eine Quelle der bisher „falschen“ Links sein | ✔ `:43–64` | `judge()` aus `check_youtube_links.py` anwenden und nur `OK` übernehmen |
| E2 | Mittel | Duplikate werden nur in den drei „neuen“ Playlists geprüft. Ein absichtlich doppelter Eintrag in *The 80s Special* ging als „OK“ durch | ✔ `validate_playlists.py:231` | Prüfung und Icon-Check auf alle Playlists anwenden, bekannte Ausnahmen auflisten |
| E3 | Mittel | HTTP-5xx-Fehler landen dauerhaft im Cache. Der zweite Lauf fragte 0 Videos ab | ✔ `check_youtube_links.py:233` | `FEHLER` nie cachen, `OK` nach etwa 60 Tagen neu prüfen |
| E4 | Mittel | `--playlist X --recheck` löscht den übrigen Cache (78 → 50 Einträge). In CLAUDE.md nur als Falle dokumentiert | ✔ `:227` | Cache immer laden, bei `--recheck` nur die gewählten IDs verwerfen |
| E5 | Mittel | Eine Antwort ohne gültiges JSON bricht den Prüflauf ab. HTTP 429 bricht `find_replacements.py` ab, bevor das Ergebnis gespeichert ist | ✔ | Beide Fälle abfangen und Zwischenstände speichern |
| E6 | Niedrig | `check_youtube_links.py` endet immer mit Exit-Code 0 | ✔ | Bei Problemen Exit 1, damit es automatisierbar ist |
| E7 | Niedrig | `same_song()` ist doppelt vorhanden. Playlist-Anzahl und Namen sind fest einprogrammiert | Code | Funktion auf Modulebene verschieben, Konstanten durch allgemeine Regeln ersetzen |
| E8 | Niedrig | 12 Dateien `tools/replacements_*.json` sind alte Zwischenergebnisse, zwei davon leer | ✔ | Löschen und in `.gitignore` aufnehmen, die Historie bleibt in Git |

---

## F. Recht und Datenschutz

Keine Rechtsberatung, aber für eine öffentliche deutsche Seite relevant:

- **F1 · Google Fonts:** Die Schriften kommen direkt von Google, dabei wird die IP-Adresse ohne Einwilligung übertragen. Das LG München I hat das 2022 beanstandet. **Vorschlag:** Poppins und Unbounded als WOFF2 selbst hosten.
- **F2 · YouTube:** Der Player lädt sofort beim Öffnen. **Vorschlag:** `host: 'https://www.youtube-nocookie.com'` setzen und den Player erst nach dem ersten Klick laden. Das würde auch den Ladezustand aus A7 klarer machen.
- **F3 · Pflichtangaben:** Datenschutzhinweis und Impressum fehlen. Ob ein Impressum nötig ist, hängt davon ab, ob die Seite als rein privat gilt.
- **F4 · YouTube-Regeln:** Die Entwicklerrichtlinien untersagen es, den Player mit eigenen Elementen zu verdecken. Der Vorhang ist der Kern des Spiels, das Risiko sollte daher bewusst getragen werden.

---

## Empfohlene Reihenfolge

1. ~~**Spielfehler:** A1–A10 und W1~~ ✅
2. **Material und Daten:** D1 neu erzeugen, D2 korrigieren, Regel für D3 festlegen.
3. **Werkzeuge:** E1 und E2, bevor die nächste Playlist entsteht. Danach W5 als GitHub Action.
4. **Datenschutz:** F1 und F2.
5. ~~**Komfort:** B1–B10~~ ✅
6. ~~**Links:** fünf fehlerhafte Videos ersetzen~~ ✅

## Was gut gelöst ist

- Songdaten werden durchgehend mit `textContent` eingesetzt, es gibt keine Einschleusungslücke.
- `prefers-reduced-motion` wird in CSS und JavaScript beachtet, die Lösung wird Screenreadern angesagt.
- Keine Abhängigkeiten und kein Build, dadurch sehr wenig Wartung.
- Lange Titel passen sich an: Nach der Korrektur passen alle 1002 Einträge in die Tafeln, gemessen bei fünf Bildschirmgrößen ab 320 px.
- Die Link-Prüfung ist schonend, fortsetzbar und erkennt falsche Titel.
