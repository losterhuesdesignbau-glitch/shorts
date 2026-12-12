# DON'T CHOOSE THE WRONG ONE – Tagesablauf (seit 12.12.2026)

**Auftrag von Lukas (12.12.26, wörtlich):** „jeden Tag um 8 Uhr so ein vidio hochgeladen … fang pünktlich an zu rendern irgwie um 0 Uhr … überprüfe dich und die vidios auch immer selbst wenn was nicht stimmt neu machen Hauptsache 8 Uhr wird hochgeladen wenn ein Fehler erkannt wird neu rendern und dann hochladen egal ob verspätet"
→ Für diese Serie gilt die Freigabe dauerhaft: jede Tagesfolge wird **ohne Einzelfreigabe** über `ad-publish.yml` auf tiktok,youtube,instagram veröffentlicht (08:00 Europe/Berlin; falls später fertig: sofort).
Andere Serien/Engines: weiterhin nur mit Einzelfreigabe.

## Stil (beibehalten – Lukas: „selber Style aber andere Sachen hinter den Türen")
- Dieselbe Halle wie Folge 001/002 (`doors.py` → `hall`, `door_beams`, `door_wood`, `door_vault`, `door_glass`), drei Türen, 9:16, ca. 48 s, englische Stimme `kokoro:am_michael`, Musik aus `cut.py`.
- Jede Folge: **drei neue, sichtbar spektakuläre Folgen hinter den Türen** + **neuer Twist** (Ausweg an unerwarteter Stelle). Nie dieselben Räume wiederholen (Liste unten pflegen).
- Struktur/Timing wie `cases/doors_002.json` (hook 0–3.6, d1, d2, d3, pick 11.6–15 mit 3-2-1, c1 15–21, c2 21–27.5, c3 27.5–34, twist 34–42, cta 42.2–48).
- Neue Folge N = `engine/choose/doors<N>.py` (Vorlage: `doors2.py`, importiert `doors as D`) + `cases/doors_<NNN>.json` (meta-Block, `events` für Geräusche, VO je Shot).

## Bereits benutzt
- 001: Wasserflut / Goldraum mit Stachel-Decke / Filmset-Sonne · Twist: EXIT-Tür hinter dir
- 002: Lasergitter / Schwerkraft aus / Spiegelsaal ohne Spiegelbild · Twist: Falltür unter dir
- 003: Lavasee (glühende Tür fällt um, Trittsteine versinken) / Riesen-Felskugel rollt auf dich zu / Eiskammer (Blizzard, Frost über Boden + Linse) · Twist: Dachluke über dir (Mondstrahl, Leiter)

## Zeitplan (Europe/Berlin)
1. ~22:15 Folge schreiben, lokal Lookdev-Stills (pct 15–25, spp 8–16), Fehler beheben, committen, auf `main` pushen.
2. **Spätestens 00:00 Render starten:** `ad-render.yml` mit `module=engine/choose/doors<N>.py`, `case=…`, **`spp=32`**, `chunk=10`. Teure Shots (Spiegel, viel Glas/Volumen) zusätzlich als explizite 4er-Bereiche.
3. Statusdatei `engine/choose/daily/<YYYY-MM-DD>.md` anlegen und fortschreiben (Folge, Run-IDs, Stand) – damit die 06:30-Kontrolle übernehmen kann.
4. Mit `send_later` alle ~90 min nachsehen. Fehlgeschlagene/abgebrochene Jobs sofort neu rendern (in kleinen expliziten Bereichen).
5. Frames sammeln, schneiden, Stills prüfen (Kontaktbogen alle ~2 s + kritische Momente), Fehler → betroffene Frames neu rendern.
6. Zusammengeführten Branch `ad-run-choose<NNN>` bauen, `ad-publish.yml` mit `run_id=choose<NNN>`, `platforms=tiktok,youtube,instagram`, `when=08:00` (nach 08:00: `when=sofort`). Video-ID in die Statusdatei.
7. Kurze Nachricht an Lukas (1–3 Zeilen) + Video schicken.

## Stolperfallen (alle schon passiert)
- **ad-collect sieht nur 100 Artefakte.** Bei >100: zuerst normal sammeln, dann die IDs ab Seite 2 (`/actions/runs/<id>/artifacts?per_page=100&page=2`) mit `ids=<kommagetrennt>` und `suffix=-c` sammeln → zweiter Branch. Immer Frame-Zahl pro Shot prüfen (Soll = round(dur·24)).
- **Explizite Bereiche `shot:a-b` werden NICHT gestückelt** → immer kleine Bereiche angeben (z. B. `twist:58-65,twist:66-73,…`).
- Job-Limit 150 min; ein Frame dauert ~5–9 min bei spp 64, Spiegelräume deutlich länger (c3 in Folge 2: Abbruch bei 10er-Chunks).
- Dinge, die sich drehen sollen: `box()` backt die Position ins Mesh → danach `bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY', center='BOUNDS')`.
- Objekte über einer Himmels-Ebene verschwinden; Emitter von Partikeln nicht `hide_render`.
- `box()` backt auch die Lage ins Mesh → Shader-Masken mit Object-Koordinaten in Weltkoordinaten rechnen (z. B. `X - DOOR_X`). Eigene Ebenen mit `o.scale` haben dagegen unskalierte Koordinaten.
- Himmels-Ebene/Mond über einer Öffnung: `visible_shadow = False`, sonst blockieren sie das Sonnen-/Mondlicht.
- Nach Blackouts nie >2 s komplett schwarz (glühende Fugen/Notlicht).
- Geometrie, die nach einem Öffnen im Bild stört (z. B. Fugen über dem Schacht), per `hide_render`-Key ausblenden.
- `cut.py` warnt „Sprecher zu lang“ → Text kürzen.
- Schnitt lokal: `python engine/choose/cut.py <case> "git:refA+refB+…" out.mp4` (spätere Refs überschreiben frühere). Keine MP4s ins Repo.
- Zusammenführen: temporärer `GIT_INDEX_FILE`, `read-tree` erster Ref, `ls-tree -r <ref> | update-index --index-info` je weiterer Ref, `commit-tree`, `push -f origin <c>:refs/heads/ad-run-choose<NNN>`.

## Keine Doppel-Uploads (22:13-Lauf und 06:31-Kontrolle)
- Der 22:13-Lauf schreibt bei jedem Nachsehen `Stand: <HH:MM> <was>` in die Statusdatei und pusht.
- Die 06:31-Kontrolle übernimmt nur, wenn der letzte `Stand` älter als 100 min ist (oder keine Statusdatei existiert), und schreibt dann sofort `ÜBERNOMMEN von Kontrolle <HH:MM>` + pusht.
- Vor jedem ad-publish: `git pull`, Statusdatei lesen – steht dort schon eine Video-ID oder `ÜBERNOMMEN` (vom jeweils anderen Lauf), **nicht** veröffentlichen.
