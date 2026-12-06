# CONTENT LAB – Betriebsanleitung (für die tägliche Claude-Sitzung)

Auftrag von Lukas (06.12.2026, vollständig in `AUFTRAG.md`): jeden Tag drei **grundlegend verschiedene** Videos
(Konzept, Bildwelt, Erzählweise) produzieren, um **16:00 Europe/Berlin** auf YouTube Shorts, TikTok und Instagram
veröffentlichen, nach **24 h** auswerten. Nur das Format mit den meisten Gesamtaufrufen (YT+TT+IG) bleibt (neue,
eigenständige Folge), die beiden anderen werden durch komplett neue Formate ersetzt. Ziel: durch echte Daten finden,
was Zuschauer sehen wollen – nicht Lukas gefallen, keine Wiederholungen.

**Upload-Freigabe:** Es gilt die Upload-Regel in `CLAUDE.md` (Lukas pflegt sie selbst). Erlaubt sie Lab-Videos ohne
Einzelfreigabe, wird um 16:00 automatisch veröffentlicht; sonst die drei fertigen Videos per SendUserFile an Lukas
schicken und auf seine Freigabe warten (dann `ad-publish` mit `when=16:00` bzw. `sofort`).
Hochgeladen wird nur über Engine 2 (`ad-publish.yml` → R2 → Orchestrator → `vf-publish`). Nie selbst/Browser.
Nie behaupten, etwas sei veröffentlicht, ohne es im ad-publish-/vf-publish-Log geprüft zu haben.

## Zeitplan (Lukas, 06.12.2026 15:12: „um 3 Uhr alle rendern und zu den Uhrzeiten hochladen“)

| Wann | Geplante Aufgabe | Was |
|---|---|---|
| täglich 03:00 | „Content-Lab Produktion (03:00)“ | Gewinner (letzte 24-h-Entscheidung, sonst vorläufiger Spitzenreiter von gestern) → neue Folge + 2 neue Formate produzieren → rendern → `ad-publish` 16:00 / 16:05 / 16:10 |
| 16:00–16:10 | Engine 2 | veröffentlicht (TikTok per vf-cancel requeue nachschieben, siehe Punkt 8) |
| täglich 16:17 | „Content-Lab Auswertung (16:17)“ | heutige Veröffentlichung prüfen, Tag von gestern nach 24 h auswerten (stats/snapshot/decide), Analyse, Dashboard, Bericht |

Tag 1 = 06.12. (SAGA, Partikel-Melodie, Marble Race #3), auf Lukas' Wunsch sofort veröffentlicht (~15:15).

## Ablauf (Produktions-Lauf 03:00: Schritte 1, 5–11; Auswertungs-Lauf 16:17: Schritte 1–4, 9–10)

1. `git pull`; diese Datei, `formats.json`, `experiments.json` lesen. CLAUDE.md beachten (keine MP4s ins Repo, keine Secrets).
2. **Veröffentlichung von heute 16:00 prüfen** (ad-publish-Läufe/vf-publish-Logs): ging alles raus? Video-IDs in
   `experiments.json` (`python lab/lab.py setvid <tag> <case> <video_id>`, ID steht im ad-publish-Log: `afterdark-…`).
   Fehler → Lukas ehrlich melden (SendUserMessage), Video trotzdem per SendUserFile schicken.
3. **Auswerten:** `python lab/lab.py stats` → `python lab/lab.py snapshot <k>` → `python lab/lab.py decide <k>`.
   Fehlende Plattform-Daten = „ausstehend“, keine voreilige Entscheidung (dann am nächsten Tag nachtragen).
   Gleichstand: Interaktionen (Likes + 3×Kommentare + 5×Shares).
   Tag noch keine 24 h alt → nur `python lab/lab.py interim <k>` (Zwischenstand, `metrics_interim`, im Dashboard „vorläufig“).
   `lab.py` nutzt nur `gh api` (REST; `gh run …` ist in der Cloud-Sitzung gesperrt). TikTok: gleichzeitig über Buffer
   gepostete Videos ordnet vf.stats nur nach Zeit zu (falsch) → lab.py ordnet über die TIKTOK-DETAIL-Zeilen
   (Caption + Dauer) zu; mehrdeutig = „nicht eindeutig“ (zählt als ausstehend).
4. **Analyse** in `experiments.json` (`analysis`) und `formats.json` (`learnings`, `result`, `status`): Warum gewann es?
   Hook, Länge, Bildsprache, Thema, Like-Rate, Kommentare. Einzelne Ausreißer nicht mit dauerhaften Formaten verwechseln
   (Verlauf über mehrere Tage ansehen). Zuschauerbindung/Absprungstellen liefert die API derzeit nicht (nur Aufrufe,
   Likes, Kommentare, Shares) – so dokumentieren.
5. **Zwei neue Formate erfinden** – nicht in `formats.json` vorhanden, grundverschieden voneinander und vom Gewinner.
   Ideenspeicher unten nutzen, aber auch völlig Eigenes. Bestehende Engines wiederverwenden/erweitern ist ok
   (Blender-Bausteine in `engine/afterdark/scene.py`, Figuren in `engine/town`, `engine/saga`, Partikel `engine/particles`,
   Physik `engine/marbles`), neue Engines in `engine/<name>/` anlegen. Formate in `formats.json` eintragen (status `aktiv`).
6. **Produzieren:** je Video Konzept, Hook in Sekunde 0–1, Drehbuch, Szenen, Musik/SFX, Untertitel wenn sinnvoll,
   `meta` (title, description, hashtags, language, question, keywords, tiktok.caption) – Texte je Plattform passend.
   Vor dem Rendern immer Standbilder in niedriger Auflösung ansehen (Ausschnitt, Belichtung, Figuren im Bild).
7. **Rendern:** `ad-render.yml` (module, case, pct, spp, chunk; nie `shots=all`, leer lassen). Neue Engine-Ordner in die
   sparse-checkout-Liste von `ad-render.yml` und einen Schnitt-Zweig in `ad-publish.yml` eintragen.
   Dann `ad-collect.yml` (run_id) → Branch `ad-run-<id>` → lokal schneiden + ansehen (Standbilder, Länge, Ton vorhanden).
8. **Veröffentlichen:** `ad-publish.yml` mit `case`, `run_id`, `platforms=tiktok,youtube,instagram`, `when=16:00` / `16:05` / `16:10`
   (Termine sind exklusiv: ein Video pro Uhrzeit, sonst rutscht es auf den nächsten Tag). Log prüfen (Termin gesetzt?). Video-ID notieren.
   **TikTok-Takt:** Der Orchestrator lässt TikTok nur 08:00/12:30/17:00/20:00 zu und bricht TikTok bei 16:xx ab. Deshalb am
   Veröffentlichungstag ~16:12 `vf-cancel.yml` mit `ids=<video_id>:tiktok,…` und `requeue=ja` starten (send_later) und im Log prüfen.
9. Neuen Tag in `experiments.json` anlegen, `python lab/lab.py dashboard`, alles committen + pushen.
10. **Bericht an Lukas** (SendUserMessage, kurz, nummeriert, Deutsch): Gewinner + Zahlen, die zwei neuen Formate,
    Probleme. Die drei fertigen Videos per SendUserFile. Dashboard-Datei `lab/dashboard.html` per SendUserFile.
11. Wenn Renders länger laufen als die Sitzung: mit `send_later` in dieser Sitzung wiederkommen und Schritte 7–10 beenden.

## Regeln

- Drei Videos = drei verschiedene Konzepte, Bildwelten, Erzählweisen. Keine drei Varianten einer Idee.
- Gewinner bekommt eine **neue** Folge (nie dasselbe Video erneut).
- Fremde Marken/Figuren nicht kopieren (eigene Designs), gemeinfreie Musik oder eigene Kompositionen.
- Ehrlich: nichts als funktionierend/veröffentlicht melden, was nicht geprüft ist.

## Ideenspeicher (noch ungetestet – frei erweiterbar)

- Weird Laws (Kugelkopf-Stadt, `engine/town`, Folge 001 existiert schon)
- Domino-/Kettenreaktions-Maschine (Rube Goldberg, Bullet-Physik wie `engine/marbles`)
- „Would you rather“ mit zwei animierten Welten nebeneinander und Ergebnis-Balken
- Mini-Doku: Maßstabsvergleich (Größe von Dingen bis zum Universum), Kamera-Zoom
- Hydraulikpresse / Zerkleinern-Simulation (Softbody/Fracture) – „satisfying“
- Zeitraffer: ein Ort über 1000 Jahre (Stadtbau-Simulation)
- Liminal Spaces / Backrooms-Kamerafahrt mit Rätsel
- Physik-Fail-Compilation von Block-Figuren (Ragdoll)
- Sortier-Algorithmen als Klang-Visualisierung
- Tier-Fakten im 3D-Diorama (Gemeinfreie Fakten, kurz, Frage am Ende)
- Interaktive Entscheidung: „Welche Tür würdest du nehmen?“ – Teil 2 nach Kommentaren
- Countdown-Ranking (Top 5) mit 3D-Objekten
