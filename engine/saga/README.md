# SAGA – Kino-Geschichten mit Block-Figuren (seit 06.12.2026)

Vorbild (Lukas 06.12.): Ich-Erzähler-Fantasy mit Roblox-ähnlichen Figuren, Akademie-Arena, Zukunfts-Stadt, Menschenmengen.
Eigene Figuren/Story, keine fremden Marken.

- `saga.py` – R6-Block-Figuren (Gesichter/Animation aus engine/town), Sets `academy` / `city`, Flügel, Menschenmengen
  (`crowds`), Raumschiffe (`ships`), Effekte (`fx`: light, beam, sparkles, puddle, dust), Zeiten day/golden/dark/darkening,
  Bewegungen `fly`, `jump`, `fall`.
- `cut.py` – `--timing` (Stimme → dur/words), Endschnitt mit 2-Zeilen-Untertiteln + Orchester (Aufbau bis zur Wendung).
- Fälle: `cases/*.json` (Format wie engine/town).

Rendern: `ad-render` module `engine/saga/saga.py`, pct 67, spp 24, chunk 20 → `ad-collect` → `ad-publish` (schneidet in der Cloud).
