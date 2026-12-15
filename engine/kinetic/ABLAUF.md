# KINETIC – tägliches 3D-Erklärvideo (seit 14.12.2026)

**Lukas' Dauerauftrag (13.12.2026, im Chat bestätigt):** „Ab jetzt täglich Kinetic“ – jeden Tag um **08:00 Europe/Berlin** ein neues
Erklärvideo im Kinetic-Stil auf **tiktok,youtube,instagram**, ohne Einzelfreigabe. Rendern ab ca. 00:00, Fehler selbst erkennen,
neu rendern und dann hochladen – auch wenn es später als 08:00 wird. (Ersetzt die Serie DON'T CHOOSE THE WRONG ONE.)

## Stil (Pflicht)
- Referenz: KineticStudios3D-Erklärvideos (Lukas' Bildschirmaufnahme). **Alle Vorgaben in `engine/kinetic/STIL.md` einhalten**:
  vereinfachter, aber sauber gestalteter 3D-Look, reiche Umgebungen (Vorder-/Mittel-/Hintergrund, Wolken, Inseln, Möwen, Häfen …),
  jede Szene zeigt das Gesprochene (Maßlinien, Pfeile, Querschnitte/Röntgen, Größenvergleiche, Vorher/Nachher), bewegte Kamera, nie lange statisch.
- Grafik: gelbe Titelkarte + Mono-Unterzeile, gelbe Zähler mit Ecken, weiße Untertitel (Zahlen gelb) – alles macht `cut.py`.
- Englisch, Stimme **`kokoro:am_adam`** (Lukas 15.12.: „voice 5“, jünger; nicht mehr am_michael), ca. 60–80 s: drei echte Dinge + Hook + Schlussfrage.
- **Themen müssen sofort packen** (Lukas 14.12.: „irgendwas, was die Leute direkt catcht“, Schiffe waren ihm zu wenig): verboten/gefährlich/geheim/unglaublich,
  Neugier-Lücke in Sekunde 0–2 („You are NOT allowed to …“, „This should not exist …“). Keine trockenen Technik-Themen.
- **Ton:** Stimme klar vorne, Atmo/Effekte leise (Lukas: Meeresrauschen darf nie die Stimme übertönen) – Werte in `cut.py` nicht lauter drehen.
- Fakten per Websuche prüfen (Zahlen, Jahre). Keine Waffen/Militär-Themen, keine echten Personen zeigen, keine Marken/Logos.

## Bühne statt Raster (Lukas 15.12.)
- Für Studio-/Infografik-Shots **`fx.stage()`** nutzen (Hex-Kacheln mit Kanten, Lichtleisten, Partikel, Intro-Welle `ripple_t=0`), NICHT mehr den flachen Rastergrund `set_lab()`.
- Mehr Tempo: kurze Sätze, Shots 2–5 s, ~50–60 s gesamt, jede Szene mit Bewegung/Pop-in. Vorlage: `plants.py`.

## Bausteine
- `trains.py` (Grundbausteine: box/cyl/sph/rod/key/Licht/Himmel/Gelände/Labor-Raster) – Vorlage Folge „trains_001“.
- `fx.py` (Wolken, Inseln, Hafen, Schlepper, Möwen, Kielwasser, Bojen, `text3d`, `measure`, `arrow`, `curved_arrow`, `pop`, Hochhaus, Fußballfeld).
- `lakes.py` (Seen-Gelände per Höhenfunktion, Flamingos, Dörfer/Häuser als Instanzen, Gaswolke, Querschnitt-Blöcke, Nacht-/Dämmerungs-Welt).
- `ships.py` = beste Vorlage (v2, nach STIL.md): pro Shot eigene Szene in `build()`, Kamera-Keys `[u, pos, look]`, optional `follow`.
- `cut.py`: Text-Syntax im `vo`: `*wort*` = gelb, `{anzeige|gesprochen}` (Zahlen IMMER ausschreiben, z. B. `{10,916|ten thousand nine hundred and sixteen}`).
  Namen, die nicht im Kokoro-Wörterbuch stehen, werden sonst stumm übersprungen (GitHub hat kein espeak): per Lautschrift aus bekannten Wörtern sprechen, z. B. `{Nyos|knee-ohs}`,
  oder umformulieren. Prüfen: `grep -i '^wort ' ~/.cache/block_studio/kokoro/kokoro-multi-lang-v1_0/lexicon-us-en.txt`.
  Shot-Felder: `title` [Name, Unterzeile], `counter` [Wert, Label, Startsekunde], `sfx` [[Sek, Name, Laut]].
- Neue Folge: `engine/kinetic/<thema>.py` + `cases/<thema>_001.json` (Pflichtfelder für ad-publish: `case_id`, `case_no`, `meta`). Dauer je Shot aus der Sprecherlänge berechnen (siehe Verlauf: tokens/say aus cut.py, dur = Länge + vo-Versatz + 0.3; Länge = len(audio) / A.SR – Audio ist auf 44,1 kHz umgerechnet, nicht 24 kHz).

## Tagesablauf (Europe/Berlin)
1. ~21:45 Thema wählen (nicht in „Bereits benutzt“), Fakten prüfen, Skript + Szenen bauen.
2. Lokal Lookdev: **jeden Shot** als Still (`--frames 0` bzw. `-1`, pct 12, spp 6) ansehen und Fehler beheben (Objekt außerhalb des Bilds,
   Kamera in Objekten, zu kleine Texte, leere Szenen, Röntgen unsichtbar). Hochformat! Lange Objekte schräg/in die Tiefe zeigen.
3. **Bis ca. 00:00** `ad-render.yml` starten: module, case, spp=24, chunk=20 (≤ 99 Jobs, sonst Sammel-Trick), parallel=20.
   Statusdatei `engine/kinetic/daily/<Datum des Uploads>.md` (Folge, Run-IDs, `Stand: HH:MM …`) anlegen und pushen.
4. Mit `send_later` ~alle 90 min nachsehen; abgebrochene Jobs in kleinen expliziten Bereichen neu rendern (`shot:a-b`, werden nicht gestückelt).
5. `ad-collect.yml` (jpeg=ja; bei >100 Artefakten: `ids` der Artefakte ab Seite 2 + `suffix=-c`), Frame-Zahlen je Shot prüfen,
   lokal schneiden: `python engine/kinetic/cut.py <case> "git:origin/ad-run-<id>[+…]" out.mp4`, Kontaktbogen kritisch prüfen, Fehler neu rendern.
6. Mehrere Runs → zusammengeführten Branch `ad-run-<name>` bauen (temporärer GIT_INDEX_FILE, read-tree, ls-tree|update-index, commit-tree, push -f).
7. `ad-publish.yml`: case, run_id (Branch ohne `ad-run-`), platforms=tiktok,youtube,instagram, when=08:00 (nach 07:50: sofort). Video-ID in Statusdatei.
8. Lukas: Video per SendUserFile + 1–2 Zeilen. Keine MP4s ins Repo.

## Keine Doppel-Uploads
- Abendlauf schreibt bei jedem Check `Stand: HH:MM …` in die Statusdatei. Die 06:31-Kontrolle übernimmt nur, wenn der letzte Stand älter als 100 min ist
  (oder keine Statusdatei existiert), und schreibt dann `ÜBERNOMMEN von Kontrolle HH:MM`. Vor jedem ad-publish: git pull, Statusdatei lesen –
  steht dort schon eine Video-ID oder ÜBERNOMMEN vom anderen Lauf: nicht veröffentlichen.

## Bereits benutzt
- trains_001: The 3 weirdest trains (Daddy Long Legs, Bennie Railplane, Brennan-Gyro-Einschienenbahn) – nicht veröffentlicht
- ships_001: These 3 ships sink on purpose (FLIP, Trieste, Blue Marlin) – Upload 14.12. 08:00
- places_001: 3 places you are NOT allowed to visit (Snake Island, Surtsey, Svalbard Seed Vault) – 14.12. veröffentlicht
- plants_001: NEVER touch these 3 plants (Gympie-Gympie, Riesen-Bärenklau, Manchinelbaum) – 15.12. für Lukas gerendert
- lakes_001: These 3 lakes can kill you (Lake Natron, Lake Nyos 1986, Lake Kivu) – Upload 15.12. 08:00
