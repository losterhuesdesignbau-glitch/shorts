# AFTER DARK – THE CASE FILES · Ablauf für neue Fälle

Seit 03.12.2026 die einzige Produktionslinie (Lukas: „komplette Engine auf diesen Stil umbauen“).
Mii Town (`engine/roblox`) ist archiviert, nicht gelöscht. **Uploads nur nach Lukas' Freigabe je Video** (04.12.: CASE 006 für TikTok freigegeben) – über `ad-publish.yml`, siehe unten.

## Stil (von Lukas abgenommen, CASE 002)
- Detektiv-Noir, Regen, Nebel, nasse Oberflächen, kühle Schatten / warme Lichter.
- Figuren bleiben **halb erkennbar**: Silhouetten, Gegenlicht, Hut-Schatten. Gesichter nie groß ausleuchten.
- Englisch, Erzähler `kokoro:am_michael` (natürlich, ohne Verfremdung), Untertitel dezent.
- Exakt 60 s, Frage ab ~54 s, Täter wird **nicht** verraten. Ende: „WHO DID IT? A · B · C – Watch the …“.

## Lukas-Feedback 04.12. (gilt ab jetzt)
- **Hook in den ersten 2 s:** Feld `"hook"` im Fall (kurzer, harter Satz in GROSSBUCHSTABEN, z. B. `"THE DOOR WAS LOCKED FROM THE INSIDE."`).
  Erscheint sofort groß im Bild mit tiefem Schlag; Stimme startet nach 0,25 s; erste Szene = stärkstes Bild (Intent `hook`).
- **Viele Kamerawechsel:** passiert automatisch – jede Szene wird in Einstellungen à ~2 s zerlegt (eng/Grund/nah/seitlich).
  Pro Szene abschaltbar mit `"coverage": false` (z. B. Überwachungsbild). Kameras nicht durch Wände: Grundkamera so setzen,
  dass zwischen Kamera und Ziel nichts steht (die Zusatzkameras liegen auf dieser Linie bzw. 0,55 m seitlich).
- **Schritte:** `"surface"` je Szene oder im Fall setzen: `concrete` (nass, draußen), `marble`/`tiles` (Villa/Bahnhof innen),
  `wood`, `carpet` (Hotelflur). Großer Hall: Fall-Feld `"indoor_hall": true`.
- Stimme bleibt `kokoro:am_michael`. Mantel unten weiter, Arme etwas vom Körper (Hände nicht im Mantel).

## Lukas-Feedback 04.12. morgens: BILD = TEXT, natürliches Tempo
- **Was gesagt wird, muss passieren** – genau auf dem Wort. Jede Szene braucht mindestens eine sichtbare Handlung:
  - Figuren: `"actions": [{"do": "point|raise_hand|look_watch|shrug|arms_crossed|hands_face|crouch|look_up|look_down|look_left|look_right|flinch|nod|head_shake|talk|turn_to", "word": "dark", "dur": 1.5}]`
    (`turn_to` braucht `"target": [x, y]`; `"hold": true` = Haltung bleiben). Wer in `statement`/`suspect` spricht, bekommt automatisch `talk`.
  - Szene: `"events": [{"do": "light_off|light_on|flicker", "target": "lamp2", "word": "dark"}, {"do": "move", "target": "envelope|boat", "word": "…", "dur": 1, "path": [[x,y,z], …]}, {"do": "door_open", "near": [x,y,z], "word": "opens"}]`
    Laternen heißen `lamp0…lamp6` (Brücke) bzw. `lamp` (Gasse). `"word"` = erstes Wort, das so beginnt; sonst `"at": 0.4` (Anteil der Szene).
  - Wortzeiten schreibt `assemble.py --timing` in jede Szene (`words`) – danach rendern.
- **Gehen ist langsam und natürlich** (1,0 m/s); reicht die Zeit nicht, wird der Weg kürzer. **Rennen:** `"walk": {"to": […], "mode": "run", "word": "…"}`.

## Fall schreiben (nur JSON, kein Python nötig)
Datei `cases/case_NNN_en.json`. Felder wie `case_002_en.json`, Szenen aber als `scene`-JSON (unten) statt Python.

1. `case_truth` **zuerst**: Täter, Motiv, Ablauf, Zeitlinie, ≥2 faire Hinweise, ≥1 falsche Fährte, `logic_check`.
2. 12 Szenen, Dramaturgie: 0–5 s Hook · 5–15 Tatort · 15–30 Verdächtige (3) · 30–45 Hinweise · 45–55 Wendung · Frage.
3. ~145–160 Wörter gesamt. Kurze Sätze, `...` für Pausen. Zahlen als Wörter in `say`, als Ziffern in `sub`.
4. Jede Szene: `intent` (hook, establish, surveillance, arrive, detail, suspect, statement, clue, tension, reveal, question),
   `anim: true` (alles außer festen Überwachungsbildern), `scene` (siehe unten), optional `keys`, `cctv`, `indoor`, `sfx: "tick"`.
5. Kein Fall darf einem früheren ähneln: `cases/REGISTER.md` lesen und neuen Eintrag ergänzen (Ort, Täterrolle, Trick, Hinweise).

### `scene`-Vokabular
```json
{"set": "hotel_corridor", "set_args": {"lights_off": [3]},
 "actors": [{"id": "elias", "look": "elias", "at": [0.2, 6.0], "z": 0, "face": 180, "hat": true, "coat": true,
             "walk": {"to": [0.1, 2.5], "until": 0.85, "stride": 0.58}},
            {"id": "otto", "look": "silhouette", "at": [1.2, 3.2], "face": 160, "look_anim": {"from": 0.2, "to": 0.7, "pitch": [0, 4], "yaw": [0, 30]}}],
 "props": [{"type": "pocket_watch", "at": [0.6, 2.7, 0], "time": "2:13"}, {"type": "hat_ground", "at": [0.2, 3, 0.012]},
           {"type": "clock", "at": [1.8, 9, 3.25], "time": "11:58", "r": 0.32}, {"type": "droplets", "at": [0.6, 2.7]}],
 "lights": [{"kind": "AREA", "at": [0, -2, 3], "energy": 40, "color": [0.5, 0.6, 0.9], "rot": [50, 0, 0], "size": 2}],
 "atmos": {"rain3d": [cx, cy, cz, sx, sy, sz, n], "dust": [cx, cy, cz, sx, sy, sz, n]},
 "camera": {"pos": [x, y, z], "target": [x, y, z], "lens": 35, "fstop": 2.2},
 "subject": "elias", "follow": "elias", "rack": [[a], [b]], "rim": ["elias"], "surface": "concrete|tiles|carpet"}
```
- Figuren-Ruheblick zeigt nach **−Y**; `face` dreht (180 = schaut nach +Y). `walk` setzt die Richtung selbst.
- `look: "elias"` nur für Elias (Hut, Mantel, Haut dunkel); alle anderen `silhouette`.

### Sets (Koordinaten)
| Set | Raum | Besonderheiten |
|---|---|---|
| `alley` | Gasse entlang +Y, Wände x=±3.75 | Laterne (-1.25, 6.5), Hotel rechts y≈11 (nur ein Fenster hell) |
| `station` | Bahnsteig x∈[-1, 4.6], Höhe z=1.0 | Gleis x≈-2.6, Uhr (1.8, 9, 3.25), Tafel y=14, Bänke |
| `control_room` | Raum x∈[-2.5, 2.5], y∈[0, 4.5] | Monitore y=4, nasser Schirm (1.45, 3.35), Tür x=0.9 / Fenster x=-1 bei y=0 |
| `wall_window` / `wall_door` | Wand bei y=0, Innenraum y>0 | Milchglas-Fenster / offene Tür mit Licht |
| `hotel_corridor` | Flur entlang +Y, x∈[-1.1, 1.1], Decke 2.8 | Türen alle 3.5 m (rechts 301–313), Zimmer 309 (y≈15.5) angelehnt, Wandleuchten |
| `hotel_room` | x∈[-2.2, 2.2], y∈[0, 5] | Bett links, Nachttisch (0.4, 4.3) mit Lampe, Wecker, halbvolles Glas, Fenster mit Regen (0.9, 5.05) |
| `villa_hall` | x∈[-5, 5], y∈[0, 12], Höhe 6 | Treppe rechts hinten (ab x=1.5, y≈10.8), Standuhr (-3.6, 11.5), Kamin rechts, Fenster links |

## Schnellformat „viral“ (seit 05.12., Standard für neue Fälle)
Recherche + eigene Zahlen (Statistik-Lauf 05.12.: CASE 006 im 60-s-Format 85 TikTok-Aufrufe, Engine-1-Videos 200–700,
bestes „VS“-Video 2.312): Entscheidend sind die ersten 1–3 s, Abschlussrate und Wiederholungen → kurz, sofort klar, lösbar.
- `"format": "quick"` in der Falldatei: 20–30 s, Stimme ab 0,1 s (Tempo `speed` 1.1, kaum Pausen), harte Schnitte mit Whoosh,
  `exposure` 0.75 (heller), `cut_every` 1.3 (Kamerawechsel innerhalb längerer Szenen).
- Aufbau: Hook (Tat + „1 von ihnen lügt“) → 3 Verdächtige je 1 kurzer Satz (`label`: „SUSPECT A“) → Frage-Shot mit
  `split` (Dreierbild aus den drei Verdächtigen-Shots, `split_labels` A/B/C) + `countdown` 3 s → Auflösung (`role: reveal`,
  `reveal_text` „IT'S B!“) mit Begründung. Der Hinweis muss **im Bild** sichtbar sein (Pausieren lohnt sich).
- Untertitel: große fette Wörter (2–3), aktives Wort gelb; `caption_y` je Shot (Hinweis nicht verdecken). Hook-Satz oben,
  kleines Banner „FIND THE CLUE · ANSWER AT THE END“.
- Shots mit `split` werden nicht gerendert (entstehen im Endschnitt). `rain: 0` schaltet 2D-Regen je Shot ab.
- Zusätzliche Regenzonen: `"atmos": {"rain3d": [[x,y,z, sx,sy,sz, n], …]}` – z. B. Tropfen, die von einem nassen Mantel fallen.

## Requisiten (seit 04.12.: „genau so“)
- Jedes Set wird automatisch dekoriert (Mitte bleibt frei für Figuren): Gasse (Tonnen, Säcke, Kisten, Fässer, Paletten, Kartons,
  Plakate, Fallrohre, Feuertreppen, Leitungen, Schilder PAWN/BAR/CLOCKS/LAUNDRY, Markisen, Zeitungen, dampfende Gullys),
  Hauswand (Tonne, Säcke, Kisten, Plakate, Fallrohre), Bahnhof (Tonnen, Automaten, Koffer, Plakate, Zeitungen), Hotelflur
  (Beistelltische mit Vasen, Pflanzen, Bilder, Zimmerservice-Tabletts, Feuerlöscher), Zimmer (Koffer, Schreibtisch, Schrank,
  Bilder, Tablett), Villa (Teppich, Sessel am Kamin, Bücherregal, Pflanzen, Kommode, Garderobe), Brücke (Tonnen, Kisten, Zeitungen).
- Abschalten: `"set_args": {"dress": false}`. Zusätzliche Requisiten: `cigarette`, `hat_ground`, `pocket_watch`, `envelope`, `rope`, …
- Gasse: `"set_args": {"lamp": [x, y]}` setzt die Laterne um. Hintertür der Bar rechts bei (3.74, 20.1) unter der Markise, BAR-Schild y=22.

## Veröffentlichen (nur mit Lukas' Freigabe)
- Falldatei bekommt einen `meta`-Block: `title`, `description`, `hashtags`, `language`, `question`, `keywords`, `tiktok.caption`.
- Nach Render + ad-collect: Workflow `ad-publish.yml` (case, run_id, platforms=tiktok, when=sofort|HH:MM|nein).
  Er schneidet das Video in der Cloud (gleiches `assemble.py`), legt es nach R2, meldet es beim Orchestrator an, lässt nicht
  gewählte Plattformen aus und reiht die gewählten ein. Hochladen macht Engine 2 (`vf-publish`). `when=nein` = nur Endschnitt-Test.

## Produktion
```bash
cd engine/afterdark
python3 shots_json.py all /tmp/prev_NNN 20 6 --case cases/case_NNN_en.json      # Vorschau (Standbilder, ~2 min) -> Kontaktbogen prüfen
python3 assemble.py --timing cases/case_NNN_en.json                              # Stimme + Szenendauern ("dur") eintragen
git add … && git commit && git push
gh api -X POST repos/losterhuesdesignbau-glitch/shorts/actions/workflows/ad-render.yml/dispatches -f ref=main \
  -f "inputs[module]=engine/afterdark/shots_json.py" -f "inputs[case]=engine/afterdark/cases/case_NNN_en.json" \
  -f "inputs[spp]=12" -f "inputs[pct]=67" -f "inputs[chunk]=30"
# fertig (Status 'completed' abwarten, sonst fehlen Teile!) -> ad-collect.yml mit run_id ->
# NUR die Ordner des Falls holen (Branch ist groß, Platte knapp – alte Klone/Arbeitsordner vorher löschen):
git clone -q --depth 1 -b ad-run-<run_id> https://github.com/losterhuesdesignbau-glitch/shorts.git /home/claude/afterdark/full_NNN
# (seit 04.12. eigener Branch je Lauf; ältere Läufe liegen im Sammel-Branch ad-renders)
# Endschnitt:
python3 assemble.py cases/case_NNN_en.json <ad-renders-klon> /home/claude/afterdark/AFTER_DARK_CASE_NNN_<Titel>.mp4
```
- Shot-IDs pro Fall mit eigenem Buchstaben (001 s, 002 p, 003 v, dann z. B. 004 h, 005 k), damit sich Ordner im Branch nicht überschreiben.
- Innenräume: in jeder Szene `"indoor": true` (Regen gedämpft).
- Rendern: ~80–100 min pro Fall auf GitHub (20 Server parallel). Endschnitt lokal ~10 min (Stimme, Ton, Qualitätsbericht).
- Qualitätsbericht: `<Ausgabe ohne .mp4>/qualitaet.md` – Befunde ansehen; zu dunkle Szenen werden automatisch korrigiert.
- MP4 **nicht** ins Repo. Lukas bekommt die Datei per Chat. Hochladen nur nach seiner Freigabe (ad-publish.yml).
