# Hinweise für Claude (Repo `shorts`)

- **Seit 03.12.2026 einzige Produktionslinie: AFTER DARK – THE CASE FILES** (`engine/afterdark/`, Blender/Cycles auf GitHub Actions).
  Ablauf, Szenen-Vokabular und Sets: `engine/afterdark/ABLAUF.md`. **Uploads nur nach Lukas' ausdrücklicher Freigabe je Video** (04.12.: CASE 006 → TikTok), über `.github/workflows/ad-publish.yml` (Engine 2 lädt hoch) –
  fertige Videos nur per Chat an Lukas schicken.
  **Ausnahme seit 14.12.2026 (Lukas' Dauerauftrag vom 13.12., im Chat bestätigt): KINETIC-Erklärvideos** (`engine/kinetic/`) – täglich neues Video, Upload um 08:00 ohne Einzelfreigabe. Ablauf: `engine/kinetic/ABLAUF.md`, Stil: `engine/kinetic/STIL.md`. (Die frühere tägliche Serie DON'T CHOOSE THE WRONG ONE ist pausiert – keine Uploads mehr ohne Freigabe.) Mii Town (`engine/roblox`) ist archiviert (nicht löschen).

- **Engine 1** = `engine/roblox/` (Block-Studio). Nicht unnötig ändern; neue Funktionen nur rückwärtskompatibel.
- **Neues Video produzieren:** episode.json (Format siehe `engine/roblox/README.md`) mit `meta`-Block
  (`title`, `description`, `hashtags`, `language`) als `episodes/queue/<kurzer_name>.json` committen und auf `main` pushen.
  Ab da läuft alles automatisch: Rendern in GitHub Actions → R2 → Orchestrator plant den nächsten freien Termin → Upload.
- **Keine MP4s ins Repo** (`videos/` ist veraltet). Speicher ist Cloudflare R2.
- **Nicht selbst hochladen** (kein ViralSpin, keine Browser-Uploads) – das macht Engine 2 (`viralflow/vf/publish.py`).
- Keine Secrets ins Repo. Doku: `viralflow/README.md`.
