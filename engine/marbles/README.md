# MARBLE RUN – realistisches Murmelrennen (seit 05.12.2026)

Lukas 05.12.: „realistischer, nicht Detektiv, was Neues“. Murmelrennen sind ein erprobtes Viral-Format
(Zuschauer wählen in Sekunde 1 eine Farbe und bleiben bis zum Ziel; Kommentare „meine Farbe hat gewonnen“).

1. **Rennen rechnen** (lokal, Sekunden): `python race.py sim races/race_XXX.json --seeds 1-14`
   – Bullet-Physik in Blender, 8 Glasmurmeln, Bahn: Falltür → Nagelfeld → 3 Rampen → Drehkreuz → Nagelfeld →
   3 Rampen → Drehkreuz → Trichter → Ziel. Bestes Rennen nach Spannung (Führungswechsel, knappes Ziel) wird gespeichert,
   inkl. Kamerafahrt (folgt der Spitze) und Bildschirmpositionen für die Namensschilder.
2. **Rendern** (GitHub, wie AFTER DARK): `ad-render.yml` mit module `engine/marbles/race.py`,
   case `engine/marbles/races/race_XXX.json`, spp 32, pct 67, chunk 15 → `ad-collect.yml` → Branch `ad-run-<id>`.
   Gerendert wird aus den gespeicherten Positionen (keine Physik in der Cloud, alle Server sehen dasselbe Rennen).
3. **Endschnitt**: `python cut.py races/race_XXX.json <ad-run-klon> <ausgabe.mp4>` – „PICK YOUR COLOR“ mit Namen,
   Countdown 3-2-1-GO, Live-Rangliste, „X TAKES THE LEAD!“, Sieger-Einblendung + Podium, „DID YOUR COLOR WIN?“,
   Kommentar-Stimme (Kokoro), Beat 124 BPM, Murmel-Klicks/Rollen aus der Simulation (stereo).
