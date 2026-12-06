# ESCAPE – „Can the ball escape?“ (seit 06.12.2026)

2D-Physik (numpy) + Zeichnung (pycairo): Ball in drehenden Neon-Ringen mit Lücke, jeder Aufprall = nächster Ton einer
gemeinfreien Melodie, Ring zerspringt beim Durchfliegen. Kein Blender, rendert in Minuten.

- `escape.py <case.json> <out.mp4> [--preview]` – sucht einen Seed mit Ziel-Länge (`target`) oder nimmt `fixed_seed`.
- Parameter im Fall unter `escape`: rings, r0, dr, ball, gravity, spin, gap_px, boost, vmin, vmax, song, hook, footer, question.
- Veröffentlichen: `ad-publish.yml` mit `case=engine/escape/cases/<fall>.json` (rendert direkt in der Cloud; `run_id` = irgendein
  vorhandener ad-run-Branch, wird nicht benutzt).
