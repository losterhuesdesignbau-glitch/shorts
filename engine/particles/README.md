# PARTICLES – Mathe-Partikel-Loops (Blender/Cycles, 9:16)

Tausende glänzende Kugeln formen Flächen, die nahtlos morphen (Schleife = Rewatch).

- `flow.py` – Render. Programme: `crown` (Kuppel→Krone→Welle, Sockel), `cube` (Würfel schält sich → Kugel → Würfel, dunkler Kern),
  `blob` (wabernde Kugel), `sheet` (Tuch fällt auf Sockel),
  `drops` (Kugeln fallen auf eine Partikel-Fläche, jeder Aufschlag = ein Ton der Melodie, Partikel springen hoch (`jump`); Lieder `ode`, `elise`, Wellen + Farbflecken; Melodien in `melody.py`). Paletten: violet, aurora, ember, candy, lime. Boden: `studio` | `blueprint`.
- `cut.py` – Bildfolge + Ambient-Pad (Schleife) + Morph-Klänge (whoosh/shimmer/chime/thud) → MP4.
- Fälle: `cases/*.json` (Shot braucht `program`, `dur`, `anim: true`).

Rendern (GitHub): `ad-render` mit `module=engine/particles/flow.py`, `case=engine/particles/cases/<fall>.json`, chunk 20.
Danach `ad-collect`, dann lokal `python cut.py <frames>/f1 <fall.json> f1 out.mp4`.
