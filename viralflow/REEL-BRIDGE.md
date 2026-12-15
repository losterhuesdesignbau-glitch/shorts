# Reel Engine in ViralFlow

## Einsatz

Die Oberfläche ist nach der Installation unter „Reel Engine“ im vorhandenen Dashboard erreichbar. Die private Ablage funktioniert ohne Shell und ohne Eingabe eines R2- oder API-Schlüssels. Anmeldung wie bisher. Im Browser den geprüften MP4-Export und sein JSON wählen und „Privat speichern“ drücken. Das schreibt die Datei nach R2 und den Datensatz in die private Importtabelle. Es startet keinen Job.

„Datei und Konten prüfen“ löst genau einen Prüfauftrag aus. Er lädt die gespeicherte Datei, prüft die Medien und fragt die vorhandenen Zielkonten ab. Die Prüfung veröffentlicht nichts. Der übliche OAuth-Client kann bei Bedarf eine abgelaufene Sitzung erneuern. Zugriff, Kontozuordnung, Limits und tatsächliche Sichtbarkeit in der Produktion müssen separat geprüft werden.

Bei einem ausdrücklichen Veröffentlichungsauftrag Titel, Beschreibungen, Hashtags, Zielnamen und IDs prüfen. „Öffentlich auf allen drei Kanälen einplanen“ gilt nur für diese Datei und die angezeigten Ziele. Die Freigabe erfordert einen höchstens 30 Minuten alten Prüfbericht. Bis zur Übernahme des Termins kann man die Freigabe zurücknehmen. Das Dashboard zeigt den Termin und aktualisiert das ausgewählte Reel alle 20 Sekunden. „Belege abgleichen“ liest bereits gespeicherte Anbieter-IDs erneut. Der Abgleich sendet keine Posts. Bei Abbruch oder unsicherem Ausgang zuerst über den jeweiligen Anbieter klären. Niemals einen neuen Upload unter anderer ID anlegen, um einen unsicheren Versuch zu wiederholen.

## Ein Einstieg für den Operator

Im Verzeichnis viralflow mit Python 3.12, FFmpeg inklusive libass und ffprobe, dem lokalen, vertrauenswürdigen Reality-Repair-Renderprojekt und einem sichtbaren Playwright-Chromium. Der normale Dashboard-Browser kann die zwei Dateien auch unabhängig von diesem optionalen Befehl übernehmen. Die Cloud-Jobs brauchen kein Playwright.

    python -m vf.reel_prepare "$PROJECT" "$OUT" --dashboard "$VF_ORIGIN" --mode private

- VF_ORIGIN ist die verifizierte HTTPS-Dashboard-Adresse ohne Pfad oder Zugangsdaten. Die Anmeldung findet nur im Browser statt. Der Befehl exportiert keine Sitzung.
- Ohne Dashboard-Option wird nur die geprüfte Lieferung erstellt. Mit --render werden in einem frischen, vertrauten Projekt die vorhandenen build.sh und finish.sh aufgerufen. Die bestehende Sicht- und Hörprüfung bleibt erhalten. Bei noch fehlendem QA-Bericht pausiert der neue Render vor der Übergabe. Nach Abschluss mit demselben Befehl ohne --render fortsetzen.
- Der Master aus der ersten Zeile von qa/films.sha256 wird gegen die Freigabe und die Textur-, Bewegungs- und Tonprüfungen des Renderprojekts abgeglichen. Die lokale Prüfung stützt sich dabei auf die gespeicherten Prüfnachweise. Die vorhandene Chatdatei ist keine Quelle. Die Auslieferung wird mit eingebrannten English.ass-Untertiteln und kopiertem AAC neu kodiert. Das Projekt muss die vereinbarte Ausgabestruktur einschließlich lines.tsv bereitstellen.
- Der Worker begrenzt die Datei standardmäßig auf 92.000.000 Byte. REEL_MAX_BYTES kann diese Grenze verringern. Liegt das effektive Cloudflare- oder Proxy-Limit darunter, denselben geringeren Bytewert mit --limit nutzen und ein frisches Ausgabeverzeichnis wählen. Die Aufbereitung erlaubt 20 bis 92 Millionen Byte als Obergrenze. Ein zu großer Export stoppt. Bereits vorhandene freigegebene Ausgaben werden nach neuer Prüfung wiederverwendet.
- --mode check öffnet den privaten Prüfweg. --mode public --accounts INSTAGRAM_ID BUFFER_TIKTOK_ID YOUTUBE_ID darf nur für einen ausdrücklich freigegebenen Film genutzt werden. Die drei nicht geheimen Konto-IDs müssen zu den abgerufenen Zielen passen. Der Befehl kann dann die Einzelfreigabe im Dashboard bestätigen und den Status beobachten. Das Schließen beendet die lokale Beobachtung. Eine bestehende Einplanung bleibt bestehen. Für die spätere Prüfung den Eintrag im Dashboard öffnen.
- Bei Browserbedienung durch den Assistenten wird die bereits angemeldete Oberfläche verwendet. Der Assistent kann die Dateiauswahl, Prüfung und bei vorliegendem Veröffentlichungsauftrag die gezielte Bestätigung übernehmen. Im lokalen Test wurden ausschließlich fiktive Konten genutzt.

## Architektur und Grenzen

Die vorhandenen Produktionspfade für Reel-Rendering und Afterdark bleiben bestehen. Die Render-Engine speichert bislang in R2 und meldet das Ergebnis signiert über VIDEO_READY. /api/engine/videos/test registriert privat. Diese Wege setzen bereits erreichbaren Speicher und signierte Kommunikation voraus. Der Import ergänzt den Dashboard-Eingang vor dem JSON-Parser. Eine normale Session, X-VF, gleicher Ursprung und bei der Cloudverarbeitung die existierende Engine-Signatur schützen die Übergabe. Der Browser kontrolliert SHA-256, R2 bekommt den erwarteten Digest beim Streamen. Das Manifest enthält die deklarierte Quell-Identität und den Sprechertext. Der Worker kennt den lokalen Master nicht und kann dessen Herkunft nicht kryptografisch bezeugen.

Die ID ist ri- plus Master-SHA-256. Der Auslieferungs-Hash ist ebenfalls eindeutig. R2-Objekte sind nach Inhalt benannt. Ein privater Import ist bis zur vollständigen Medienprüfung Quarantäne. Engine 2 erzwingt Dateigröße, Prüfsumme, MP4-Kennung, MOV-Demuxer, H.264, 1080 × 1920, 24 fps, 1440 Frames, Stereo-AAC bei 48 kHz, 60 Sekunden und vollständige Dekodierung vor der Freigabe sowie erneut vor dem Upload. Die Titelerzeugung läuft mit dem vorhandenen buildMetadata. Das Beispielprojekt ist auf englische Reality-Repair-Clips ausgerichtet.

Die zusätzlichen D1-Tabellen reel_imports und reel_results isolieren die Aufträge von den alten Wiederholungs- und Storypfaden. Die Vergabe berücksichtigt gemeinsam verfügbare Slots, Plattformtakt, globale Schalter, Privatsphäre, vorliegende Verbindungen, Kollisionen und die Instagram-Quote. Die übrigen Anbieter erzwingen ihre eigenen Limits. Der vorhandene Cron prüft zusätzlich nur fällige Reel-Freigaben. Der Dashboard-Knopf ruft weder tick noch die globale Steuerung auf. Die eingeschränkte Engine-2-Action akzeptiert ausschließlich vf-reel und arbeitet je nach signiert bestätigtem Zustand mit check, send oder sync. Sie verwendet Storage, Orchestrator und die existierenden Plattformadapter. Die ursprünglichen vf-publish- und vf-render-Workflows bleiben unverändert.

Bedingte Zustandswechsel, eine einmalige Dispatch-Kennung und ein atomarer Claim pro Ziel schützen vor Wiederholungen. Bei einem unsicheren externen Schreibvorgang wird kein zweiter Post ausgelöst. Es gibt keine verteilte Transaktion über die Anbieter. Nach Beginn können einzelne Plattformen erfolgreich sein, während andere scheitern. Ein fehlender Beleg bleibt offen. Bei Zeitüberschreitung ohne verlässliche Rückmeldung ist eine manuelle Prüfung nötig. Private Importobjekte werden vom bisherigen automatischen Löschen ausgenommen. Speicher und unvollständige Importe bei der Einführung überwachen.

## Anbieter und KI-Kennzeichnung

- [Buffer TikTok](https://developers.buffer.com/types/TikTokPostMetadataInput.html) erhält metadata.tiktok.isAiGenerated, automatic und shareNow. Nur ein eindeutig bestimmter aktiver Kanal ist zulässig. Eine vorhandene optionale Variable BUFFER_TIKTOK_CHANNEL_ID grenzt die Auswahl ein. Es gibt keinen Wechsel auf einen nativen Entwurf. Die [TikTok-Vorgabe](https://support.tiktok.com/en/using-tiktok/creating-videos/ai-generated-content) wird zusätzlich im Text kenntlich gemacht.
- [Meta IGUser Media](https://developers.facebook.com/docs/graph-api/reference/shadow-ig-user/media/) dokumentiert is_ai_generated für den Facebook-Graph-Pfad v27.0. Nur bei diesem vorhandenen Anmeldeweg nutzt der Import diese Version pro Auftrag. Die Versionsvorgabe des übrigen Projekts bleibt erhalten. Bei Instagram Login wird ein bereits vorhandener eindeutig namensgleicher [Instagram-Kanal in Buffer](https://developers.buffer.com/types/InstagramPostMetadataInput.html) mit Typ reel und isAiGenerated benötigt. Fehlt er, ist die gemeinsame Freigabe gesperrt. Keine automatische Kontoverknüpfung. Siehe auch [Meta zur Kennzeichnung](https://about.fb.com/news/2024/04/metas-approach-to-labeling-ai-generated-content-and-manipulated-media/).
- [YouTube](https://developers.google.com/youtube/data/reference/rest/v3/videos) bekommt status.containsSyntheticMedia und privacyStatus public. Erst die abgefragte verarbeitete öffentliche Ressource mit passender Kanal-ID führt zum Status öffentlich. Das KI-Feld ist beim späteren Lesen nicht abrufbar. Ein nicht auditiertes API-Projekt kann die Sichtbarkeit begrenzen.
- [Buffer-Poststatus](https://developers.buffer.com/types/PostStatus.html) und [Post](https://developers.buffer.com/types/Post.html) unterscheiden unter anderem scheduled, sending, sent, draft und error. Ein Beleg mit Link zeigt die Übertragung an. Weder ein Buffer-Auftrag noch ein Instagram-Permalink beweisen allein die öffentliche Sichtbarkeit. Diese bleibt bis zur gesonderten Bestätigung offen. Die Veröffentlichung als öffentlich lässt sich über das geprüfte TikTok-Metadatenschema nicht erzwingen.

## Rollout nur nach gesonderter Freigabe

1. Patch gegen den im Prüfbericht angegebenen Git-Stand in einer isolierten Arbeitskopie mit git apply --check prüfen und lokal anwenden. Keine Medien in Git übernehmen. Der bestehende vf-deploy-Workflow kann bei Änderungen unter viralflow/worker auf main automatisch ausrollen.
2. In einer getrennten Testumgebung zuerst das additive worker/schema.sql anwenden. Code ohne die neuen Tabellen kann die gemeinsame Slotabfrage nicht verwenden. Die Action benötigt die bestehenden GitHub-Bindungen für VF, R2 und Buffer. repository_dispatch setzt das Vorhandensein des Workflows auf dem Standardbranch voraus. In Staging ausschließlich Mockanbieter und eigene Testressourcen verwenden. Keine Produktivschalter betätigen.
3. Nach gesonderter Rollout-Entscheidung Dashboard, Action und Worker abgestimmt aktivieren. Vor Freigaben private Anmeldung, realen Body-Grenzwert, R2-Prüfsumme, D1, Kontenzuordnung, API-Version, Berechtigungen, Plattformlimits und KI-Kennzeichnung kontrollieren. Für den ersten echten Post ist eine getrennte Entscheidung erforderlich.
4. Zum Rückbau offene geplante Einträge einzeln zurücknehmen, laufende Vorgänge und Belege prüfen, vorherige Worker-Fassung wiederherstellen und die neue Action außer Betrieb nehmen. Daten und Dateien erhalten. Eine laufende externe Veröffentlichung ist durch einen Code-Rollback nicht rückgängig zu machen.

## Lokale Tests

Im Ordner viralflow mit PYTHONPATH=. und installierten Projektabhängigkeiten. Die zusätzliche Browserprüfung braucht Node 24, Python Playwright, Chromium über CHROMIUM und die zusammengehörige MP4 und JSON mit demselben Basisnamen.

    python reel_tests/offline.py
    node --test worker/test/*.test.js
    python reel_tests/smoke.py "$DELIVERY_MP4"

Der Offline-Test blockiert externe Python-Sockets und begrenzt die alten Plattformtests auf den eigenen Mockserver. Die Browserprüfung arbeitet mit lokalem SQLite, R2-Dateisimulation, abgefangenem GitHub-Dispatch, Testanmeldung und simulierten Plattformaufrufen. Sie prüft keine echten Konten, Cloudflare-Laufzeit oder öffentlichen Posts.
