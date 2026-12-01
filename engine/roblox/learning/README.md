# Engine 2.0 – Lern-System (seit 30.11.2026)

Kreislauf je Video (echt, persistent, nachprüfbar – alles als Dateien in diesem Ordner):

1. **Rendern** (GitHub Actions, `viralflow/vf/render_job.py`) → nach der QA misst `analyse.py` das fertige MP4 + Skript
   (Grafik, Kamera, Story, Audio, Produktion, je 0–100 Punkte) und schreibt eine Zeile `LEARN_JSON {...}` ins Render-Log.
2. **Archiv** (Morgenlauf): `archiv.py import` holt alle neuen LEARN_JSON-Zeilen → `archiv.jsonl` (1 Zeile je Video).
   `archiv.py stats` holt Aufrufe/Likes je Plattform → `performance.json`.
3. **Lernen**: `lernen.py` verknüpft beides → `erkenntnisse.json` + `ERKENNTNISSE.md`
   (Leistungs-Index je Merkmal, A/B-Tests, Qualitäts-Trend je Woche, Regeln fürs nächste Video).
4. **Anwenden** (Engine v2, `studio.py → apply_learning`): A/B-Gewinner (z. B. Stimme), Intro-Satz mit den besten Aufrufen
   (3 von 4 Fällen, sonst weiter testen), Warnungen bei wiederholten Sets / zu wenig Abwechslung.
5. **Engine-Verbesserungen** (Code) laufen nur durch das Qualitäts-Tor `gate.py`:
   Referenz-Folgen rendern → mit letzter stabiler Version vergleichen → nur bei „BESTANDEN“ freigeben (Eintrag `engine-stable-…` mit Commit in
   `versionen.jsonl`, `baseline.json`). `gate.py rollback` setzt die Engine auf die letzte stabile Version zurück.

A/B-Tests stehen in `ab_tests.json` (Stimmen-Test Fenrir/Puck am 01.12. beendet – Lukas: wieder Frauenstimme af_heart). Gewinner = je Variante ≥ 4 Videos und ≥ 15 % Vorsprung.
