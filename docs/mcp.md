# HomeAtlas per MCP

HomeAtlas bringt einen MCP-Server mit. Damit kann ein KI-Assistent wie Claude direkt nachsehen, was im Homelab läuft, statt dass du Listen kopierst.

- Adresse: `http://<homeatlas>:8099/mcp` (Transport „Streamable HTTP“, zustandslos)
- Anmeldung: API-Schlüssel aus **System → API-Schlüssel** als `Authorization: Bearer ha_…`
- Recht **Lesen** genügt für alle lesenden Werkzeuge. Schreibende Werkzeuge gibt es nur mit **Ändern**.
- Zugangsdaten der Anbindungen gibt kein Werkzeug heraus.

## Werkzeuge

| Werkzeug | liefert |
| --- | --- |
| `homeatlas_overview` | Zahlen, Ampel, offene Probleme, Lage je Bereich |
| `homeatlas_find_devices` | Suche nach Name, Hostname, IP, MAC, Raum, Typ |
| `homeatlas_get_device` | alles zu einem Gerät, mit Verbindungen, Checks, Diensten, Patchstand |
| `homeatlas_list_services` | Dienste mit Namen, Proxy-Ziel, Zertifikat, Auffälligkeiten |
| `homeatlas_list_names` | DNS-Namen aus Pi-hole, OPNsense, Cloudflare, Caddy |
| `homeatlas_patch_state` | welche Rechner Updates, Sicherheitsupdates oder einen Neustart brauchen |
| `homeatlas_backup_state` | letzte Sicherung je System, Probleme, Systeme ohne Sicherung |
| `homeatlas_list_tasks` | offene und abgeleitete Aufgaben |
| `homeatlas_impact` | was ausfällt, wenn ein Gerät ausfällt |
| `homeatlas_networks` | Netze und VLANs |
| `homeatlas_recent_changes` | letzte Änderungen |

Mit einem Schlüssel mit dem Recht **Ändern** kommen dazu:

| Werkzeug | tut |
| --- | --- |
| `homeatlas_create_task` | Aufgabe anlegen |
| `homeatlas_complete_task` | Aufgabe erledigen |
| `homeatlas_add_dns_record` | DNS-Eintrag in Pi-hole anlegen |
| `homeatlas_remove_dns_record` | DNS-Eintrag in Pi-hole löschen |
| `homeatlas_control` | Container, VM oder LXC starten, stoppen, neu starten (nur mit Steuer-Haken in der Anbindung) |
| `homeatlas_publish_service` | Dienst anlegen, optional DNS setzen, Caddy-Block liefern |

Die DNS-Werkzeuge brauchen zusätzlich den Schreib-Haken in der Pi-hole-Anbindung. Alle Änderungen an Pi-hole stehen im Protokoll, mit dem Namen des Schlüssels.

## Einbinden

**Claude Code** spricht HTTP direkt:

```
claude mcp add --transport http homeatlas http://192.168.178.40:8099/mcp --header "Authorization: Bearer ha_DEIN_SCHLUESSEL"
```

**Claude-Desktop-App** startet lokale Programme. Dafür gibt es eine kleine Brücke, die nur Python 3 braucht: `http://<homeatlas>:8099/static/mcp/homeatlas-mcp.py` herunterladen und in `claude_desktop_config.json` eintragen:

```json
{
  "mcpServers": {
    "homeatlas": {
      "command": "python3",
      "args": ["/pfad/zu/homeatlas-mcp.py"],
      "env": {
        "HOMEATLAS_URL": "http://192.168.178.40:8099",
        "HOMEATLAS_TOKEN": "ha_DEIN_SCHLUESSEL"
      }
    }
  }
}
```

Unter Windows heißt der Befehl meist `python` statt `python3`.

## Grenzen

- HomeAtlas bleibt im eigenen Netz. Die Claude-App auf dem Handy und claude.ai im Browser erreichen einen MCP-Server nur über eine öffentliche Adresse. Mit dieser Entscheidung funktioniert MCP also vom Rechner im Heimnetz oder im VPN aus (Desktop-App, Claude Code), nicht vom Handy.
- Notizen und Gerätenamen gehen als Daten an den Assistenten. Wer dort Text ablegt, der wie eine Anweisung aussieht, sollte das wissen.
- Der Schlüssel steht in der Konfigurationsdatei des Clients im Klartext. Deshalb einen eigenen Schlüssel je Client und nur das Recht, das gebraucht wird.

## Stand der Prüfung

Getestet ist das Protokoll mit automatischen Tests und die Brücke gegen einen laufenden HomeAtlas. Nicht getestet ist das Einbinden in die Claude-Desktop-App und in Claude Code selbst.
