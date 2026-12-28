# Sicherheit

## Schwachstelle melden

Bitte kein öffentliches Issue mit Einzelheiten. Gibt es im Repository unter **Security** den Knopf **Report a vulnerability**,
nutze ihn. Sonst reicht ein Issue ohne Details mit der Bitte um Kontakt.

Unterstützt wird der aktuelle Stand von `main`.

## Betrieb


- Den Port `8099` nicht direkt ins Internet freigeben. Von außen gehört ein Reverse Proxy mit HTTPS davor.
- Das erste Konto direkt nach dem Start anlegen oder `HOMEATLAS_PASSWORD` setzen. Bis dahin kann es jeder im Netz tun.
- Der eingebundene Docker-Socket entspricht Root-Rechten auf dem Host. Ohne Docker-Anbindung die Zeile aus der `docker-compose.yml` entfernen.
- Zugangsdaten der Anbindungen liegen verschlüsselt in der Datenbank, der Schlüssel in `data/secret.key`. Das Verzeichnis `data` schützen,
  den JSON-Export ebenso: Er enthält die Zugangsdaten im Klartext.
- Tokens für Anbindungen nur mit den Rechten anlegen, die gebraucht werden. Schreiben, Steuern und Updates per Klick sind ab Werk aus.
- `HOMEATLAS_SSO_PROXIES` nur auf die Adresse des eigenen Reverse Proxys setzen. Wer von dort kommt, kann sich als beliebiger Benutzer ausgeben.
