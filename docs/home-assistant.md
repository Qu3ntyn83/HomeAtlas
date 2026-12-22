# HomeAtlas in Home Assistant

HomeAtlas liefert unter `/api/summary` wenige Zahlen und eine Ampel. Home Assistant liest sie mit der eingebauten RESTful-Integration. Daraus lassen sich Karten, Automationen und Benachrichtigungen bauen.

Es gibt zwei Wege: die Integration über HACS (empfohlen) oder REST-Sensoren von Hand.

## Weg A: Integration über HACS

1. In HomeAtlas unter **System → API-Schlüssel** einen Schlüssel mit dem Recht **Lesen** erzeugen.
2. In HACS oben rechts **Benutzerdefinierte Repositories** öffnen, `https://github.com/Qu3ntyn83/HomeAtlas` als Typ **Integration** hinzufügen und „HomeAtlas“ installieren. Home Assistant neu starten.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen → HomeAtlas**, Adresse und Schlüssel eintragen.

Es entsteht ein Gerät „HomeAtlas“ mit:

- Sensor **Lage** (In Ordnung, Hinweise, Handlungsbedarf), die Liste der Probleme steht als Attribut `problems` dabei
- Binärsensor **Problem** (an bei Handlungsbedarf), gut für Automationen
- Zähler: Geräte, online, offline, fehlgeschlagene Checks, Rechner mit Handlungsbedarf, offene Updates, Sicherheitsupdates, Firmware- und Image-Updates, ablaufende Zertifikate, Backup-Probleme, offene und überfällige Aufgaben, Probleme

Abgefragt wird alle zwei Minuten. Ohne HACS: den Ordner `custom_components/homeatlas` aus dem Repo nach `config/custom_components/` kopieren.

## Weg B: REST-Sensoren von Hand

### 1. Schlüssel

In HomeAtlas unter **System → API-Schlüssel** einen Schlüssel mit dem Recht **Lesen** erzeugen und in Home Assistant in `secrets.yaml` ablegen:

```yaml
homeatlas_token: "Bearer ha_DEIN_SCHLUESSEL"
```

### 2. Sensoren (`configuration.yaml`)

```yaml
rest:
  - resource: http://192.168.178.40:8099/api/summary
    headers:
      Authorization: !secret homeatlas_token
    scan_interval: 120
    sensor:
      - name: "HomeAtlas Lage"
        unique_id: homeatlas_lage
        value_template: "{{ value_json.level }}"
        json_attributes:
          - problems
          - problem_count
          - version
      - name: "HomeAtlas Geräte offline"
        unique_id: homeatlas_offline
        value_template: "{{ value_json.offline }}"
        state_class: measurement
      - name: "HomeAtlas Checks fehlgeschlagen"
        unique_id: homeatlas_checks_down
        value_template: "{{ value_json.checks_down }}"
        state_class: measurement
      - name: "HomeAtlas Sicherheitsupdates"
        unique_id: homeatlas_security_updates
        value_template: "{{ value_json.security_updates }}"
        state_class: measurement
      - name: "HomeAtlas Updates offen"
        unique_id: homeatlas_updates
        value_template: "{{ value_json.updates_pending }}"
        state_class: measurement
      - name: "HomeAtlas Aufgaben überfällig"
        unique_id: homeatlas_tasks_overdue
        value_template: "{{ value_json.tasks_overdue }}"
        state_class: measurement
```

`level` ist `ok`, `warn` oder `bad`. Weitere Felder der Antwort: `devices`, `online`, `checks`, `hosts_reporting`, `hosts_need_action`, `firmware_pending`, `certs_expiring`, `backups_failing`, `tasks_open`, `updated`.

## Karte

```yaml
type: markdown
title: Homelab
content: >
  {% set p = state_attr('sensor.homeatlas_lage', 'problems') or [] %}
  {% if p %}{% for x in p %}- {{ x }}
  {% endfor %}{% else %}Alles in Ordnung.{% endif %}
```

## HomeAtlas als Seite einbetten

Mit der Karte „Webseite“ lässt sich HomeAtlas ganz einbetten. Das geht nur, wenn beide über dasselbe Protokoll laufen: Rufst du Home Assistant über HTTPS auf (zum Beispiel über Home Assistant Cloud), blockiert der Browser eine eingebettete HTTP-Seite. Außerdem musst du im eingebetteten Fenster einmal bei HomeAtlas angemeldet sein.

## Stand der Prüfung

Die Integration ist mit vier Tests gegen den Kern von Home Assistant 2026.2 geprüft (Einrichtung, Fehlerfälle, 15 Entitäten, Entladen). Nicht geprüft sind die Installation über HACS und der Betrieb in einem laufenden Home Assistant. Die YAML-Beispiele für Weg B sind nicht gegen ein laufendes Home Assistant geprüft.
