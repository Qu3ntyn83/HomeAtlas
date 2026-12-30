# Änderungen

Die laufende Version steht auf der Anmeldeseite und unter *System*.

## 1.2.0 – 30.12.2026

- Überwachung → Verbindungen: Weltkarte der Verbindungen ins Internet, Liste je Server und Dienst, live und im Rückblick
  (24 Stunden, 7 und 30 Tage). Quelle ist die Zustandstabelle der OPNsense; ab Werk aus
- Linux-Melder 1.5: meldet auf Docker-Hosts, welcher Container mit welchem Ziel spricht
- Land und Betreiber aus einer lokalen Geo-Datenbank: DB-IP Lite ohne Konto oder MaxMind GeoLite2 mit eigenem Schlüssel

## 1.1.0 – 29.12.2026

- Neue Zählung: App und GitHub-Release tragen ab jetzt dieselbe Nummer. 1.1.0 folgt direkt auf 0.53; das Release `1.0` vom Dezember
  enthielt den Stand 0.29.
- README, Funktionsliste und Bilder auf aktuellem Stand

## 0.53 – 27.12.2026

- Übersicht „Was braucht mich gerade?“: Dringendes und Aufschiebbares getrennt
- Menü mit neun Einträgen, zusammengehörige Seiten als Reiter
- Graphen mit Achse, Schwellwerten, Zoom und Vergleich mit einem zweiten Gerät
- Ausgefallene Checks quittieren, mit Notiz und Frist
- SNMP: WLAN-Schnittstellen nach Fehlerquote bewertet statt nach Fehlerzahl

## 0.51 bis 0.52 – 26.12.2026

- Geräteliste mit Zustand, Tags, eigenen Bereichen und Sammelaktionen
- Gäste: fremde Geräte dauerhaft ausblenden
- Backrest-Abfrage repariert (0.52.1)

## 0.42 bis 0.50 – 23. und 24.12.2026

- Linux-Melder im Minutentakt, dazu Hardware-Zustand (SMART, ZFS, RAID) und Inventar
- Verlauf je Gerät als Graph, Schwellwerte allgemein und je Gerät
- Alarmlogik: Wartung, Quittieren, Bestätigung vor dem Alarm
- Updates per Klick: Linux über den Melder, Container über Dockhand
- Switchports per SNMP: Durchsatz, Fehler, Auslastung, PoE, Link-Verlust
- Prozesse und Logmuster im Linux-Melder, Syslog-Empfang für Geräte ohne Melder
- OPNsense: Patch-Stand im Versionsvergleich (0.50.1)

## 0.30 bis 0.41 – 22. und 23.12.2026

- Topologie: Verbindungen zwischen denselben Karten bündeln
- Zugangsdaten verschlüsselt, API-Schlüssel, Protokoll
- Dienste aus Pi-hole, Caddy, Cloudflare und Docker, Zertifikatsablauf
- Patchstand mit Melder-Skripten für Linux und Windows, endoflife.date, Container-Images und QNAP-Firmware
- Aufgaben und Lage nach Bereich, wählbare Startseite
- MCP-Server, Home-Assistant-Integration für HACS
- Schreiben mit Freigabe: Pi-hole, Cloudflare, Assistent „Dienst veröffentlichen“
- Steuern mit Freigabe: Container, VMs und LXC starten, stoppen, neu starten
- Backup-Stand aus Proxmox Backup Server und Backrest
- Anmeldung über ein Login-Portal (Authentik Forward-Auth)

## 0.29 – 26.11.2026 (Tag `1.0`)

- Firmware- und Update-Stände der Hardware

## 0.25 bis 0.28 – 21. bis 25.11.2026

- Umbenennung von LabVis in HomeAtlas, neues Logo
- Etagen für Räume, Geräte in verschachtelten Bereichen und an Bridges
- Automatische Sicherungen
- UniFi-Anbindung, Benachrichtigungsziele mit Ruhezeiten, Patchpanel-Ports, „Nicht mehr gesehen“

## 0.15 bis 0.24 – 15. bis 21.11.2026

- Anbindungen für QNAP, Synology, IPMI/Redfish und Docker
- IPAM und DNS mit direkter Anbindung an die OPNsense
- Eigene Gerätetypen und Icons, Smarthome-Verbindungsarten, Internetzugang
