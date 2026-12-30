# Drittquellen

Diese Dateien stammen aus fremden Projekten und stehen unter deren eigener Lizenz:

| Datei | Quelle | Lizenz |
|---|---|---|
| `app/static/icons/glyph-*.svg` | [homelab-diagram](https://github.com/Goblinmine/homelab-diagram), (c) Goblinmine | MIT |
| `app/static/world.json` (Ländergrenzen, erzeugt mit `tools/build_world.py`) | [world-atlas](https://github.com/topojson/world-atlas) aus [Natural Earth](https://www.naturalearthdata.com) | gemeinfrei |
| `app/static/fonts/` (Fira Sans, Fira Code) | [Fira](https://github.com/mozilla/Fira) | SIL Open Font License 1.1 |

Nicht im Repo, aber zur Laufzeit geladen, wenn *Verbindungen* eingeschaltet ist (nach `data/geo`):

| Daten | Quelle | Lizenz |
|---|---|---|
| Länder und Betreiber zu Adressen (Standard) | [DB-IP Lite](https://db-ip.com) – IP Geolocation by DB-IP | CC BY 4.0, Namensnennung auf der Seite *Verbindungen* |
| dasselbe, wahlweise | [MaxMind GeoLite2](https://www.maxmind.com) | GeoLite2 End User License Agreement, eigenes Konto nötig |
