<p align="center"><img src="docs/logo.png" alt="HomeAtlas – Homelab &amp; Network Visualization" width="300"></p>

# HomeAtlas

Interaktive Homelab-Dokumentation in **einem Docker-Container**: Topologie, Racks, Netzwerke, IPAM und DNS, Internetzugang,
Smarthome-Vernetzung, Überwachung, Patchstand und Backups – gefüllt von einem Netzwerk-Scan und von Anbindungen an Proxmox, Docker,
OPNsense, Home Assistant, NAS und IPMI.

Projektseite: [HomeAtlas auf powerscripting.de](https://powerscripting.de/projekte/homeatlas.html). Die Einrichtung Schritt für Schritt steht im [Guide](https://powerscripting.de/guides/homeatlas.html).

![Übersicht „Was braucht mich gerade?“ mit einem Ausfall und aufschiebbaren Punkten](docs/screenshots/lagebild.png)

| Topologie | Patchstand |
|---|---|
| ![Geräte als Karten, Kabel nach Geschwindigkeit und VLAN gefärbt](docs/screenshots/topologie.png) | ![Offene Updates, Neustarts und Plattenbelegung je Rechner](docs/screenshots/patchstand.png) |
| **Überwachung** | **Racks** |
| ![Überwachung mit Bereichen, Verlauf und einem Ausfall](docs/screenshots/ueberwachung.png) | ![Rack-Ansicht mit Geräten, Patchpanel, Kabelführung und Blende](docs/screenshots/racks.png) |
| **Netzwerke** | **Gerätedetails** |
| ![Netzwerke und VLANs mit Adressraster](docs/screenshots/netzwerke.png) | ![Seitenleiste mit Zustand und Details eines Geräts](docs/screenshots/geraet.png) |

<p align="center">
  <img src="docs/screenshots/handy-lagebild.png" alt="Übersicht auf dem Handy" width="260">
  &nbsp;&nbsp;
  <img src="docs/screenshots/handy-ueberwachung.png" alt="Überwachung auf dem Handy" width="260">
</p>

<sub>Die Bilder zeigen eine Testinstanz mit erfundenen Daten (Version 0.53).</sub>

## Funktionen auf einen Blick

| Bereich | Kurz |
|---|---|
| **Topologie** | Ordner-Karten, Kabelbreite = Geschwindigkeit, VLAN-Farben, VMs/Container als Chips, Räume mit Etagen, Bereiche, Größe ziehbar, SVG-Export |
| **Verbindungen** | Kabel, WLAN, WAN, API, logisch und Smarthome: Zigbee, Z-Wave, Thread, Matter, BLE, DECT, Homematic IP, EnOcean, 433/868 MHz, LoRa, IR, MQTT, KNX, Feldbus, USB |
| **Geräte** | mehrere Adressen je Gerät, Zusammenführen, Notizen, Sammeländerung, eigene Gerätetypen und hochgeladene Icons |
| **Racks** | HE-genau, Patchpanels mit beschrifteten Ports, Rackböden, Blenden, Kabelführungen |
| **Netzwerke** | VLANs, IP-Raster und Adress-Tabelle mit CSV-Export, WLANs/SSIDs |
| **IPAM & DNS** | Adresskarte je Netz, Konflikte, nächste freie Adresse, DNS-Abgleich; DNS-Einträge und DHCP-Reservierungen direkt in der OPNsense anlegen |
| **Internetzugang** | Anbieter, Zugang, Bandbreite, IP-Art je Leitung; Zustand, Latenz und WAN-Adresse live aus der OPNsense |
| **Überwachung** | Checks aus der Dokumentation erzeugen, Übersicht nach Overlook-Vorbild, Benachrichtigung an ntfy, Gotify, Telegram, Discord, Slack, Webhook, E-Mail mit Ruhezeiten, Gatus-Export |
| **Verbindungen** | Weltkarte und Liste: welcher Server und welcher Container spricht mit welchem Land und Betreiber, live aus der OPNsense und im Rückblick |
| **Updates** | Firmware- und Update-Stände aus UniFi, OPNsense, Proxmox, Synology, QNAP und Home Assistant, neuere Container-Images, Hinweis am Gerät und per Benachrichtigung, Versionen überspringen |
| **Patchstand** | Melder für Linux und Windows: offene Updates, Neustart, Platten, SMART, ZFS und RAID, Verlauf als Graph; Updates auf Wunsch per Klick |
| **Dienste** | Namen aus Pi-hole, OPNsense, Caddy und Cloudflare, bekannte Docker-Anwendungen automatisch, Zertifikatsablauf |
| **Backups** | Stand aus Proxmox Backup Server und Backrest |
| **Scan** | nmap mit Port-, Web- und SNMP-Erkennung, MACs anderer VLANs über die ARP-Tabelle der Firewall, Aufräumen „Nicht mehr gesehen“ |
| **Anbindungen** | Proxmox, Docker (lokal oder per Proxy), SNMP/LLDP, OPNsense, UniFi, Home Assistant, QNAP, Synology, IPMI/Redfish, Proxmox Backup Server, Backrest, Dockhand, Pi-hole, Caddy, Cloudflare; dazu MCP-Server und Home-Assistant-Integration |
| **Übersicht** | „Was braucht mich gerade?“: Dringendes und Aufschiebbares getrennt, Hochrechnung für volle Platten, Quittieren direkt aus der Liste |
| **Oberfläche** | einklappbares Menü mit neun Einträgen, Unterseiten als Reiter, eigene Links, Suchfelder in allen Auswahllisten, Handy-tauglich, Benutzer mit Lese-/Schreib-/Admin-Recht |

Die vollständige Liste steht in **[FEATURES.md](FEATURES.md)**, Änderungen je Version im [CHANGELOG](CHANGELOG.md).

## Start

```bash
git clone https://github.com/Qu3ntyn83/HomeAtlas.git homeatlas && cd homeatlas
cp .env.example .env        # Passwort für das erste Konto setzen
docker compose up -d --build
```

Danach `http://<host>:8099` öffnen. Alle Daten liegen in `./data`.

### Konfiguration

| Einstellung | Wo | Bedeutung |
|---|---|---|
| `HOMEATLAS_PASSWORD` | `.env` | legt beim ersten Start das erste Konto an; leer = Einrichtung im Browser |
| `HOMEATLAS_USER` | `docker-compose.yml` | Name des ersten Kontos (Standard `admin`) |
| `HOMEATLAS_PORT` | `docker-compose.yml` | Port der Weboberfläche (Standard `8099`) |
| `HOMEATLAS_SSO_PROXIES` | `.env` | Adressen/Netze des Reverse-Proxys für das Login-Portal, kommagetrennt; leer = aus (siehe unten) |
| `HOMEATLAS_SSO_ADMIN_GROUPS`, `HOMEATLAS_SSO_WRITE_GROUPS` | `.env` | Gruppen aus dem Portal, die **Admin** bzw. **Ändern** bekommen (Standard Admin: `authentik Admins`), alle anderen **Lesen** |
| `TZ` | `docker-compose.yml` | Zeitzone |
| `./data:/data` | Volume | Datenbank, Icon-Zwischenspeicher, hochgeladene Icons |
| `/var/run/docker.sock` | Volume (`:ro`) | lokaler Docker für die Docker-Anbindung; Zeile entfernen, wenn nicht gewünscht |

Scan-Takt, Abgleich der Anbindungen, SNMP-Community, Titel, Benachrichtigungen und Sicherungen stehen unter *System*.

Der Container läuft im **Host-Netz** mit `NET_RAW`/`NET_ADMIN`: Nur so liefert der Scan MAC-Adressen im eigenen Netz und Ping funktioniert.
Für andere VLANs muss die Firewall den Zugriff vom HomeAtlas-Host erlauben; MAC-Adressen kommen dort aus der ARP-Tabelle der OPNsense.

## Aktualisieren

```bash
./update.sh
```

Das Skript holt den aktuellen Stand, baut das Image neu, startet den Container frisch und zeigt am Ende die laufende Version.
Die Version steht auch auf der Anmeldeseite und unter *System*. Eine offene Seite lädt sich nach einem Update von selbst neu.

## Anmeldung und Rechte

- **Erstes Konto:** über `HOMEATLAS_PASSWORD` (das frühere `LABVIS_PASSWORD` gilt weiter), sonst fragt die Seite beim ersten Aufruf nach Benutzername und Passwort – dann direkt
  nach dem Start einrichten, bis dahin könnte es jeder im Netz tun. Die Variablen wirken nur, solange es kein Konto gibt.
- Weitere Benutzer legt ein Admin unter *System → Benutzerverwaltung* an:

  | Recht | darf |
  |---|---|
  | **Lesen** | alles ansehen, SVG exportieren, eigenes Passwort ändern |
  | **Ändern** | zusätzlich dokumentieren, scannen, Anbindungen und Checks pflegen, DNS/DHCP in der OPNsense ändern (wenn freigegeben) |
  | **Admin** | zusätzlich Benutzer, Systemeinstellungen, Export und Wiederherstellung |

- Passwörter als scrypt-Hash, Sitzungen als HttpOnly-Cookie (30 Tage); ein Passwortwechsel meldet die anderen Sitzungen ab;
  nach fünf Fehlversuchen ist die Anmeldung von dieser Adresse kurz gesperrt.
- **Login-Portal (Authentik, Forward-Auth):** Steht `HOMEATLAS_SSO_PROXIES`, übernimmt HomeAtlas den Benutzer aus der Kopfzeile
  `X-Authentik-Username` und meldet ihn ohne eigenes Passwort an. Beim ersten Besuch entsteht das Konto (mit zufälligem Passwort,
  also nur über das Portal nutzbar); das Recht kommt bei jeder Anmeldung aus `X-Authentik-Groups`. Ein vorhandenes lokales Konto
  gleichen Namens wird angemeldet, behält aber sein Recht. Abmelden führt zum Abmelden im Portal.
  Voraussetzungen, sonst kann sich jeder per gefälschter Kopfzeile anmelden:
  - HomeAtlas ist nur über den Proxy erreichbar oder `HOMEATLAS_SSO_PROXIES` enthält **nur** die Adresse, von der der Proxy kommt
    (Sicht des Containers). Nicht über `127.0.0.1` anbinden: Von dort wertet uvicorn X-Forwarded-For aus, HomeAtlas sähe dann die Adresse des Browsers.
  - Der Proxy prüft jeden Seitenaufruf. `/api/` und `/healthz` dürfen im Portal ausgenommen sein (Skripte mit API-Schlüssel);
    dort wertet HomeAtlas die Kopfzeile nie aus.
  - Der Proxy entfernt eingehende `X-Authentik-*`-Kopfzeilen des Browsers (Caddy: `request_header -X-Authentik-*` vor `forward_auth`).
- **Passwort vergessen:** `docker compose exec homeatlas python -c "from app import db; db.x('DELETE FROM sessions'); db.x('DELETE FROM users')"`
  löscht alle Konten; danach greift wieder die Ersteinrichtung.

### API-Schlüssel

Für Skripte und Werkzeuge ohne Anmeldung: unter **System → API-Schlüssel** einen Schlüssel erzeugen und als `Authorization: Bearer ha_…` mitschicken.

| Recht | darf |
| --- | --- |
| Melden | nur Meldungen abliefern (Melder-Skripte auf den Hosts) |
| Lesen | alles ansehen |
| Ändern | zusätzlich dokumentieren |

Ein Schlüssel hat nie Admin-Rechte und kommt nicht an Benutzer, Einstellungen, Export, Sicherungen oder andere Schlüssel. Er wird nur beim Anlegen angezeigt, gespeichert ist nur sein Hash.

### Zugangsdaten und Protokoll

Passwörter und Tokens der Anbindungen und Benachrichtigungen liegen verschlüsselt in der Datenbank. Der Schlüssel dazu steht in `data/secret.key` (wird beim ersten Start erzeugt) oder kommt aus `HOMEATLAS_SECRET_KEY`. Er ist in den Sicherungen nicht enthalten: Wer nur eine Sicherung erbeutet, kommt nicht an die Zugangsdaten. Der Preis: Auf einem neuen Host muss der Schlüssel zusätzlich zurückgespielt werden, sonst sind die Zugangsdaten neu einzutragen. Unter **System → Zugangsdaten** lässt er sich nach Eingabe des eigenen Passworts anzeigen, um ihn zum Beispiel im Passwortmanager abzulegen.

Der JSON-Export enthält die Zugangsdaten weiterhin im Klartext.

**System → Protokoll** zeigt, was HomeAtlas an anderen Systemen geändert hat (DNS-Einträge, DHCP-Reservierungen) und wer es ausgelöst hat.

## Anbindungen einrichten

Anbindungen legst du unter *Anbindungen* an. Beim Anlegen wählst du ein dokumentiertes Gerät oder einen Fund; passende Treffer sind markiert.
Der Scan schlägt die passende Anbindung auch selbst vor.

**Proxmox** – read-only Token:

```bash
pveum user add homeatlas@pve
pveum aclmod / -user homeatlas@pve -role PVEAuditor
pveum user token add homeatlas@pve homeatlas --privsep 0
```

Token-ID `homeatlas@pve!homeatlas` und das Secret eintragen. Wichtig ist `--privsep 0`: Ein Token mit „Privilege Separation" (Standard in der
Weboberfläche) erbt die Rechte des Benutzers nicht und sieht dann keine Gäste. Für einen solchen Token die Rolle direkt vergeben:
`pveum aclmod / -token 'homeatlas@pve!homeatlas' -role PVEAuditor` – HomeAtlas erkennt den Fall und meldet ihn. Gelesen werden Nodes (CPU, RAM, Version), VMs und
LXC-Container samt IP (bei VMs nur mit QEMU-Guest-Agent) und die ausstehenden Paket-Updates je Node. Für die Updates reicht
PVEAuditor (Sys.Audit) bei aktuellen Versionen; ältere Proxmox-Versionen verlangen dafür Sys.Modify – fehlt das Recht, steht es im Status,
der Rest funktioniert. Bereits gescannte Hosts mit gleicher IP oder gleichem Namen werden übernommen statt doppelt angelegt.

**Docker** – für den Host, auf dem HomeAtlas selbst läuft: Anbindung „Docker" anlegen und die API-URL **leer lassen**. HomeAtlas liest dann über
den Docker-Socket, der in der `docker-compose.yml` eingebunden ist (`/var/run/docker.sock`). Das funktioniert neben Dockhand oder Portainer,
die denselben Socket nutzen. HomeAtlas liest nur; wer den Socket nicht einbinden will, entfernt die Zeile und nutzt auch lokal einen Socket-Proxy.

Für alle anderen Docker-Hosts einen read-only Socket-Proxy starten und `http://<host>:2375` eintragen:

```yaml
services:
  socket-proxy:
    image: tecnativa/docker-socket-proxy
    restart: unless-stopped
    environment: { CONTAINERS: 1 }
    volumes: ["/var/run/docker.sock:/var/run/docker.sock:ro"]
    ports: ["2375:2375"]     # nur intern erreichbar machen!
```

**SNMP (v2c)** – Community unter *System*. Liest Systemname, Ports mit Status, Geschwindigkeit und PVID sowie LLDP-Nachbarn.
Stimmt ein Nachbarname mit einem dokumentierten Gerät überein, entsteht daraus ein Kabel mit der ausgehandelten Geschwindigkeit.

**OPNsense** – API-Key und Secret (System → Zugang → Benutzer → API-Schlüssel), Adresse und Port der Weboberfläche (80 = ohne TLS).
Der API-Benutzer braucht Leserechte auf Schnittstellen/VLANs, Unbound bzw. Dnsmasq, Kea, ARP-Tabelle und Gateways, für den Firmware-Stand
zusätzlich „System: Firmware“. Gelesen werden VLANs
und Subnetze sowie alles für *IPAM & DNS* und *Internetzugang*. Mit dem Haken „Änderungen an DNS-Einträgen und DHCP-Reservierungen
erlauben“ (und Schreibrechten des API-Benutzers) kann HomeAtlas DNS-Einträge und Reservierungen anlegen, ändern und löschen.
Ohne TLS gehen API-Schlüssel unverschlüsselt durchs Netz – für den Schreibzugriff die Weboberfläche besser auf HTTPS umstellen.

**UniFi Network** – Adresse der Konsole (UDM, UCG, Cloud Key) bzw. der selbst betriebenen Network Application. Port 443 (UniFi OS)
oder 11443 (UniFi OS Server) oder 8443 (Network Application, z. B. im Docker – nicht 8080, das ist nur der Inform-Port der Geräte);
leer lassen probiert alle und merkt sich den gefundenen Port. API-Keys gibt es nur unter UniFi OS; für die selbst betriebene
Network Application einen lokalen Benutzer anlegen. Standort-ID (meist `default`, steht in der Adresszeile unter `/manage/<ID>/`). Unter UniFi OS am besten ein API-Key (Network →
Einstellungen → Control Plane → Integrationen); sonst ein lokaler Benutzer („Nur lokaler Zugriff“, Rolle „Nur ansehen“) – Ubiquiti-Konten
mit Zwei-Faktor gehen nicht.
Gelesen werden Gateway, Switches und Access Points samt Uplinks (Kabel mit Port, Mesh per WLAN) und die verbundenen Clients. Clients werden
vorhandenen Geräten über MAC oder IP zugeordnet und bekommen ihre Verbindung: per Kabel zum Switch-Port oder per WLAN mit SSID zum AP.
Roamt ein Gerät, wandert die Verbindung mit; von Hand dokumentierte Verbindungen haben Vorrang (fehlende Ports werden dort ergänzt).
Mit dem Haken „Unbekannte Clients als Geräte anlegen“ landen alle übrigen im Bereich „UniFi-Clients“; Name, Typ und Platz kannst du danach
frei ändern, sie werden nicht überschrieben.

**Home Assistant** – URL (`http://<ha>:8123`, bei neu installiertem Home Assistant OS ab 2026.8 ohne Port) und ein langlebiges Zugriffstoken (HA: Profil → Sicherheit). Der erste Abruf zeigt nur,
welche Integrationen wie viele Geräte haben. Unter *Bearbeiten* wählst du aus, welche übernommen werden (z. B. `hue`, `tplink`,
`smartthings`, `roborock`). Danach gilt:

- Geräte mit einer MAC, die HomeAtlas schon kennt, werden nicht doppelt angelegt, sondern um Name, Typ, Hersteller, Modell und Raum ergänzt.
- Kennt der Scan ein Gerät nur mit IP (anderes VLAN, daher keine MAC), ordnet HomeAtlas es über die Netzwerk-Tracker in HA zu
  (UniFi, FRITZ!Box: MAC ↔ IP) und trägt die MAC nach. Schon doppelt angelegte Geräte werden dabei wieder zusammengeführt.
- Geräte hinter einer Bridge (z. B. Hue-Lampen) erscheinen als Chips in der Karte der Bridge; ab drei Geräten ohne Bridge entsteht ein Bereich je Integration.
- HA-Bereiche werden zu Räumen, „unavailable" zu offline. Reine Anwesenheits-Tracker werden nie als Gerät angelegt.
- Die Platzierung passiert nur beim ersten Mal; verschiebst du ein Gerät, bleibt das so.

**QNAP** und **Synology** – QTS bzw. DSM kennen keine API-Schlüssel. Am NAS einen eigenen Benutzer in der Gruppe *administrators*
anlegen, ohne zweistufige Anmeldung, mit langem Zufallspasswort und ohne Zugriff auf Freigaben. HomeAtlas meldet sich an, liest Modell,
Firmware, Netzwerkkarten, Platten und Volumes und meldet sich wieder ab. Ports: QNAP 443 (8080 ohne TLS), Synology 5001 (5000 ohne TLS).

**IPMI / Redfish** (Supermicro, iDRAC, iLO) – Adresse des BMC und ein Benutzer (Operator oder ReadOnly). Unter „Gehört zu Gerät“ den Server
wählen: die BMC-Adresse wird dann dessen zusätzliche Adresse „IPMI“, die Kacheln (Mainboard, Zustand, Sensoren, Netzteile) erscheinen am Server.
Ältere Boards brauchen eine aktuelle BMC-Firmware für Redfish.

### Backups: Proxmox Backup Server und Backrest

Die Seite **Backups** zeigt, wann jedes System zuletzt gesichert wurde, wie voll die Datastores sind und welche Systeme gar nicht gesichert werden. Beide Anbindungen lesen nur.

| Anbindung | liest | braucht |
| --- | --- | --- |
| Proxmox Backup Server | Sicherungsgruppen je Datastore, Füllstand | API-Token mit der Rolle „DatastoreAudit“ auf `/datastore` |
| Backrest (restic) | letzte Sicherung je Plan aus dem Verlauf | Benutzer und Passwort, falls Backrest eine Anmeldung verlangt |

VMs und Container ordnet HomeAtlas über die Proxmox-ID zu, Hosts und Backrest-Pläne über den Namen. Was nicht passt, ordnest du über „Gerät“ von Hand zu; das bleibt beim nächsten Abgleich erhalten. Eine Sicherung gilt nach 36 Stunden als veraltet (je Anbindung einstellbar). Veraltete oder fehlgeschlagene Sicherungen und volle Datastores erscheinen als Aufgabe und lösen einmal eine Benachrichtigung aus.

### Abfragen ins Internet (abschaltbar)

Unter **System → Abfragen ins Internet** lassen sich zwei Quellen einschalten. Beide sind ab Werk aus und laufen dann einmal am Tag.

| Quelle | fragt | überträgt |
| --- | --- | --- |
| endoflife.date | bis wann ein Betriebssystem noch Updates bekommt | den Produktnamen, zum Beispiel `debian` |
| Container-Registry | ob es zum Tag eines Images ein neueres Abbild gibt | Image-Name und Tag an die jeweilige Registry |

Abgelaufene oder bald ablaufende Systeme und Container mit neuerem Image erscheinen im Patchstand und als abgeleitete Aufgabe. Erkannt werden Debian, Ubuntu, Proxmox VE, Alpine, Rocky, Alma, RHEL, Fedora, openSUSE Leap, OPNsense, Windows Server und Windows 10/11. Selbst gebaute Images und Images, die auf eine Prüfsumme festgelegt sind, werden übersprungen. Die QNAP-Firmware kommt ohne Internetabfrage von HomeAtlas aus: Das NAS prüft selbst, HomeAtlas liest das Ergebnis.

### Verbindungen ins Internet (abschaltbar)

Unter **Überwachung → Verbindungen** zeigt HomeAtlas, mit welchen Zielen im Internet Server und Dienste sprechen: als Weltkarte, als Liste
je Gerät und im Rückblick. Ab Werk aus; ein Admin schaltet es dort über *Einstellungen* ein.

| Baustein | Aufgabe |
| --- | --- |
| OPNsense-Anbindung | Die Zustandstabelle der Firewall wird alle 60 Sekunden abgefragt (einstellbar). Der API-Benutzer braucht Zugriff auf `/api/diagnostics/firewall/*`. |
| Linux-Melder ab 1.5 | Meldet auf Docker-Hosts, welcher Container hinter einer Verbindung steckt (aus `conntrack` oder `/proc/net/nf_conntrack`, nur als root). Abschalten mit `REPORT_CONNS=0`. |
| Geo-Datenbank | Land und Betreiber einer Adresse. Standard ist DB-IP Lite ohne Konto; mit Konto-Nummer und Lizenzschlüssel geht MaxMind GeoLite2. |

Was man wissen sollte:

- Erfasst werden nur Geräte aus den Bereichen Server, Speicher und Dienste und nur Ziele im Internet. Handys, PCs, Smarthome und Gäste bleiben draußen.
- Die Firewall kennt nur die Adresse des Hosts. Container im Host-Netz und Prozesse direkt auf dem Host erscheinen deshalb unter dem Host.
- HomeAtlas fragt in Abständen ab. Verbindungen, die zwischen zwei Abfragen entstehen und enden, fehlen. Für lückenlose Daten braucht es NetFlow und ein eigenes Werkzeug.
- Verkehr innerhalb eines VLANs läuft nicht über die Firewall und taucht nicht auf.
- Die Geo-Datenbank wird einmal im Monat von db-ip.com (oder MaxMind) geladen und liegt in `data/geo`. Das ist die einzige Verbindung ins Internet für diese Funktion;
  einzelne Adressen werden nirgends angefragt.
- Aufgehoben wird verdichtet: eine Zeile je Stunde, Gerät, Ziel und Port, nach 8 Tagen je Tag, nach 90 Tagen (einstellbar) gelöscht.
- „Neu“ ist ein Land, mit dem ein Gerät in den letzten 24 Stunden zum ersten Mal gesprochen hat, sofern das Gerät schon mindestens zwei Tage beobachtet wird.

### Dienste: Pi-hole, Caddy, Cloudflare

Die Seite **Dienste** zeigt, unter welchen Namen ein Dienst erreichbar ist und auf welchem Gerät er läuft. Alle drei Anbindungen lesen nur.

Dienste entstehen auch direkt aus den Geräten. Findet der Docker-Abgleich eine bekannte Anwendung wie Immich, n8n oder Paperless-ngx, legt HomeAtlas den Dienst selbst an: Adresse ist die IP des Docker-Hosts mit dem veröffentlichten Port. Container, die HomeAtlas nicht kennt, erscheinen auf der Seite Dienste als Vorschlag. Im Gerätepanel gibt es dazu **Als Dienst anlegen**. Löschst du einen automatisch angelegten Dienst, kommt er beim nächsten Abgleich nicht zurück.

| Anbindung | liest | braucht |
| --- | --- | --- |
| Pi-hole (ab Version 6) | lokale DNS-Einträge und CNAMEs | App-Passwort (Einstellungen → Weboberfläche / API) |
| Caddy | Routen der Admin-API, Ablauf der Zertifikate | erreichbare Admin-API, siehe unten |
| Cloudflare DNS | öffentliche A-, AAAA- und CNAME-Einträge | API-Token mit „Zone → DNS → Lesen“ |

Host-Overrides einer angebundenen OPNsense zählen ebenfalls als interne Namen. Aus jeder Caddy-Route entsteht ein Dienst; Name, Icon, Gerät und Notiz lassen sich danach frei ändern und bleiben beim nächsten Abgleich erhalten.

HomeAtlas meldet unter „Auffällig“:

- ein interner Name zeigt auf den Reverse Proxy, dort gibt es aber keine Route
- eine Route hat keinen internen DNS-Eintrag
- der interne Eintrag zeigt nicht auf den Reverse Proxy
- ein Zertifikat läuft in weniger als 14 Tagen ab (dazu kommt eine Benachrichtigung)

**Caddy-Admin-API freigeben.** Ab Werk lauscht sie nur auf `localhost:2019` und hat keine Anmeldung. Läuft Caddy auf einem anderen Host als HomeAtlas, im globalen Block des Caddyfile zum Beispiel:

```
{
	admin 192.168.1.10:2019 {
		origins 192.168.1.10:2019
	}
}
```

Wer die API erreicht, kann Caddy vollständig umkonfigurieren. Den Port deshalb per Firewall nur für den HomeAtlas-Host öffnen. Diese Konfiguration ist nicht gegen eine echte Installation geprüft; meldet Caddy 403, stimmt der Eintrag unter `origins` nicht mit der Adresse überein, die in HomeAtlas eingetragen ist.

### Patchstand: Melder auf den Hosts

Die Seite **Patchstand** zeigt je Rechner offene Updates (mit Anteil Sicherheitsupdates), einen ausstehenden Neustart, die vollste Platte und fehlgeschlagene Dienste. Die Daten kommen von einem kleinen Skript auf dem Rechner. Unter Linux meldet es sich alle fünf Minuten mit Platten, Last, Speicher und Diensten; die Paketliste prüft es einmal am Tag und schickt dazwischen den gemerkten Stand mit. Unter Windows meldet es sich einmal am Tag. HomeAtlas greift dafür nicht selbst auf die Rechner zu, es braucht also keine SSH-Schlüssel und keine Admin-Konten.

1. Unter **System → API-Schlüssel** einen Schlüssel mit dem Recht **Melden** erzeugen.
2. Linux (Debian, Ubuntu, Proxmox, RHEL und Verwandte, openSUSE, Alpine, Arch mit `checkupdates`), als root:
   ```
   curl -fsSO http://homeatlas:8099/static/report/homeatlas-report.sh
   sh homeatlas-report.sh --install http://homeatlas:8099 ha_DEIN_SCHLUESSEL
   ```
   Ein dritter Wert setzt den Abstand in Minuten (Standard 5). `PKG_H` in `/etc/homeatlas-report.conf` bestimmt, wie oft die Paketliste neu geprüft wird (Standard 24 Stunden), `homeatlas-report --full` prüft sofort. Wer den Melder schon eingerichtet hat, führt die beiden Zeilen noch einmal aus; bis dahin meldet er weiter täglich.
3. Windows (PowerShell 5.1 als Administrator):
   ```
   .\HomeAtlas.SendReport.v1.ps1 -SaveToken
   .\HomeAtlas.SendReport.v1.ps1 -Install -Url http://homeatlas:8099
   ```

Der Melder ändert nichts am System. Unter Linux liest er, was der Paketmanager bereits weiß; mit `REFRESH=1` in `/etc/homeatlas-report.conf` holt er vorher die Paketlisten. Ein Rechner wird über seine IP-Adresse oder seinen Namen dem Gerät zugeordnet, sonst erscheint er unter „Melder ohne Gerät“.

Der Linux-Melder liest außerdem den Zustand der Hardware: SMART je Platte (dafür muss `smartmontools` installiert sein), ZFS-Pools, Linux-RAID und Temperaturen. Dazu schickt er ein Inventar (Modell, Seriennummer, Prozessor, Arbeitsspeicher, Platten, Netzwerkkarten), das im Gerätepanel unter „Inventar“ steht.

Aus den Meldungen entsteht ein **Verlauf**: Last, Arbeitsspeicher, Plattenbelegung und Temperaturen stehen im Gerätepanel als Graph. Einzelwerte bleiben 48 Stunden, Stundenwerte 30 Tage, Tageswerte gut ein Jahr.

Die Grenzen für Platte, Arbeitsspeicher, Last, Temperaturen und SSD-Verschleiß stellst du unter **Patchstand → Schwellwerte** ein, abweichend je Gerät im Gerätepanel. Die Zahlen unten sind die Werte ab Werk.

**Wartung und Quittieren:** Im Gerätepanel lässt sich ein Gerät für 1, 4 oder 24 Stunden in Wartung setzen. In der Zeit geht für das Gerät und alles, was darauf läuft, keine Nachricht raus; der Zustand wird weiter erfasst. Im Patchstand lässt sich ein Problem quittieren: Es zählt dann nicht mehr als Handlungsbedarf, bis es verschwindet. Bei Meldern im Minutentakt geht ein Problem erst raus, wenn es in zwei Meldungen hintereinander steht.

Als Problem gelten: Sicherheitsupdates, ausstehender Neustart, Platte ab 85 % (ab 92 % dringend), fehlgeschlagene Dienste, SMART-Fehler, defekte Sektoren, ein Pool oder RAID, der nicht in Ordnung ist, zu warme Platten, eine um mehr als zwei Minuten falsche Uhr und eine Meldung, die länger als das Doppelte des Abstands ausbleibt. Für jedes neu aufgetretene Problem geht einmal eine Benachrichtigung raus.

### Prozesse und Logs

Der Linux-Melder prüft auf Wunsch, ob bestimmte Prozesse und Dienste laufen, und sucht in Logs nach Mustern.

```
# /etc/homeatlas-report.conf
WATCH_PROCS="nginx postgres"          # Prozessnamen, exakt wie in ps
WATCH_UNITS="docker.service"          # systemd-Dienste
LOG_KERNEL=1                          # Kernel-Log auf Speichermangel und Plattenfehler prüfen (Standard)

# /etc/homeatlas-report.logs  –  Name|Quelle|Regex, Quelle ist "journal" oder eine Datei
Anmeldung fehlgeschlagen|journal|Failed password for
Backup-Fehler|/var/log/backup.log|ERROR|FATAL
```

Ein Prozess, der nicht läuft, ist ein Problem wie eine volle Platte. Logtreffer sind Ereignisse: Gemeldet wird, was seit der letzten Meldung neu dazukam, sofort und je Muster höchstens einmal je Stunde; im Patchstand steht der Treffer einen Tag. Die Logs selbst bleiben auf dem Rechner, HomeAtlas bekommt nur die Zahl der Treffer und die letzte Zeile.

### Geräteliste, Tags und Sammelaktionen

Unter **Geräte** stehen alle Geräte in einer Liste, jedes mit seinem Zustand: ausgefallene Checks, Probleme aus Melder und Switchports, offene Updates, ausstehender Neustart, Wartung. Was sonst auf Überwachung, Patchstand und Gerätepanel verteilt ist, steht hier in einer Zeile.

- **Gruppieren** nach Typ, Bereich, Raum oder Tag; Gruppen lassen sich einklappen, Auffälliges steht oben.
- **Filtern** auf Geräte mit Problemen, mit Updates oder in Wartung; die Suche findet Name, IP, Tag und den Text eines Problems.
- **Tags** sind freie Wörter. Du setzt sie in der Liste über „+“ oder im Gerätepanel. Ein Klick auf einen Tag zeigt alle Geräte, die ihn tragen.
- **Bereich:** Er ergibt sich aus dem Gerätetyp (Netzwerk, Server, Speicher …). Über die Sammelaktion „Bereich“ bekommt ein Gerät einen eigenen, frei benannten. Eigene Typen legst du weiter unter System → Gerätetypen an.
- **Sammelaktionen:** Geräte ankreuzen (oder eine ganze Gruppe), dann Tags, Typ, Bereich, Raum oder Wartung für alle setzen. Löschen verlangt die Zahl der Geräte als Bestätigung.
- Der Hinweis auf Updates führt in den **Patchstand dieses Geräts**; dort zeigt „Alle Geräte zeigen“ wieder die ganze Liste.

### Gäste

Geräte, die nicht zum Haushalt gehören (Besuch, Nachbarn im Gäste-WLAN, das Handy des Handwerkers), kennzeichnest du als **Gast**: in der Geräteliste über die Sammelaktion „Als Gast“, im Gerätepanel oder bei einem neuen Fund über „Gast“.

Ein Gast verschwindet aus Topologie, Geräteliste, Dashboard, Patchstand, Aufgaben und MCP. Seine Checks werden abgeschaltet, Nachrichten gibt es zu ihm keine. Gelöscht wird er nicht: HomeAtlas erkennt ihn über MAC- oder IP-Adresse wieder, wenn Scan oder Anbindung ihn das nächste Mal sehen, und meldet ihn nicht erneut als Fund. Die Adresse bleibt im IPAM als belegt sichtbar.

Unter **Geräte → Gäste** stehen alle Gäste mit Adresse und letztem Kontakt; dort holst du sie zurück oder löschst sie. Handys mit wechselnder MAC-Adresse erscheinen in jedem neuen WLAN als neues Gerät; das lässt sich nur am Handy abstellen.

### Syslog von Netzwerkgeräten

Für Geräte, auf denen kein Melder laufen kann (Switches, Access Points, Firewall, NAS, USV), nimmt HomeAtlas Syslog per UDP an. Einschalten unter **System → Syslog-Empfang**, dann am Gerät als Syslog-Ziel die Adresse von HomeAtlas und den Port (Standard 514) eintragen.

- Aufgehoben wird nur, was mindestens die eingestellte Stufe hat (Standard: Warnung), höchstens 30 Zeilen je Absender und Minute, 50.000 Zeilen insgesamt, für die eingestellte Zahl von Tagen (Standard 7).
- Die Absender-Adresse bestimmt das Gerät. Zeilen unbekannter Absender stehen mit ihrer Adresse in der Liste.
- Meldungen ab „Kritisch“ gehen als Nachricht raus, dazu alles, was auf ein eigenes Muster passt (`Name|Regex`), je Absender und Muster höchstens alle zehn Minuten.
- Ansehen unter **Überwachung → Syslog** und im Gerätepanel.

Das ist kein Log-Archiv. Firewall-Logs mit Zehntausenden Zeilen am Tag gehören in ein dafür gebautes Werkzeug.

### Switchports

Die SNMP-Anbindung liest bei jedem Abgleich (Standard alle 15 Minuten) die Zähler der Ports und rechnet daraus Durchsatz, Auslastung und neue Übertragungsfehler. Im Gerätepanel des Switches stehen sie unter „Ports“, dazu das PoE-Budget, wenn der Switch es meldet.

Als Problem gelten: mehr als 100 Übertragungsfehler seit dem letzten Abgleich, bei WLAN-Schnittstellen eine Fehlerquote ab 2 %, Auslastung ab 90 %, PoE-Budget ab 90 % belegt und ein Port ohne Link, an dem laut Doku (Verbindung mit Portangabe) ein Gerät hängt. Die Grenzen stehen unter **Patchstand → Schwellwerte**. Für Ports mit dokumentierter Verbindung oder LLDP-Nachbar gibt es einen Verlauf des Durchsatzes.

WLAN-Schnittstellen eines Access Points (Namen wie `wifi1ap4`, `ath0`, `wlan0`) verlieren im Normalbetrieb Pakete: Clients am Rand der Reichweite, Geräte im Stromsparmodus. Eine feste Zahl an Fehlern sagt dort nichts. HomeAtlas liest für sie zusätzlich die Paketzähler und bewertet je Richtung den Anteil der Fehler an den Paketen seit dem letzten Abgleich. Unter 1000 Paketen in einer Richtung gibt es keine Bewertung. Liefert das Gerät keine Paketzähler, meldet die Schnittstelle keine Übertragungsfehler.

### Updates per Klick

HomeAtlas greift weiterhin nicht selbst auf die Rechner zu. Der Klick im Patchstand legt einen Auftrag ab; der Linux-Melder holt ihn mit seiner nächsten Meldung ab, spielt die Updates ein (`apt-get dist-upgrade`, `dnf upgrade`, `zypper update`, `apk upgrade`, `pacman -Syu`) und meldet Ergebnis und Ausgabe zurück.

- **Freigabe auf dem Rechner:** in `/etc/homeatlas-report.conf` `ALLOW_UPDATE=1` eintragen, für den Neustart zusätzlich `ALLOW_REBOOT=1`. Ohne den Eintrag führt der Melder nichts aus, egal was HomeAtlas schickt. Er kennt nur diese zwei Aktionen.
- **Auslösen** darf nur ein Admin in der Oberfläche, kein API-Schlüssel. Jeder Auftrag steht im Schreibprotokoll.
- **Neustart:** Standard ist, dass ein nötiger Neustart nur gemeldet wird („Neustart steht aus“) und einen eigenen Knopf hat. Je Gerät lässt sich merken, dass nach dem Update bei Bedarf neu gestartet wird.
- **Snapshot:** Bei Gästen aus einer Proxmox-Anbindung legt HomeAtlas auf Wunsch vorher einen Snapshot an (Recht `VM.Snapshot` am Token). Schlägt der Snapshot fehl, gibt es keinen Auftrag.
- **Container** aktualisiert HomeAtlas nicht selbst, sondern über die Anbindung **Dockhand**: Sie liest, für welche Container ein neues Abbild bereitsteht, und stößt mit dem Haken „Updates auslösen erlauben“ das Update in Dockhand an. Dockhand selbst und HomeAtlas sind ausgenommen.
- Firmware von OPNsense, NAS und UniFi wird nicht per Klick eingespielt.

### Schreiben: Pi-hole und „Dienst veröffentlichen“

Mit dem Haken „Lokale DNS-Einträge anlegen und löschen erlauben“ in der Pi-hole-Anbindung kann HomeAtlas A- und CNAME-Einträge in Pi-hole anlegen und löschen. Pi-hole lässt das mit einem App-Passwort nur zu, wenn dort `webserver.api.app_sudo` eingeschaltet ist. Jede Änderung steht unter **System → Protokoll**. Zeilen, die in Pi-hole mehrere Namen enthalten, fasst HomeAtlas nicht an.

**Dienst veröffentlichen** (Seite Dienste) fragt Name, Gerät und Port ab und erledigt dann drei Dinge:

1. legt den Dienst in HomeAtlas an,
2. setzt auf Wunsch den DNS-Eintrag in Pi-hole (er zeigt auf den Reverse Proxy),
3. gibt den passenden Block für das Caddyfile aus.

An Caddy ändert HomeAtlas bewusst nichts: Die Admin-API schreibt nur in die laufende Konfiguration, beim nächsten Neuladen aus dem Caddyfile wäre die Änderung weg.

### Steuern: Container, VMs und LXC

Mit dem Haken „Starten, Stoppen und Neustarten erlauben“ in einer Docker- oder Proxmox-Anbindung bekommt das Gerätepanel die Knöpfe **Starten**, **Stoppen** und **Neu starten**. Mehr kann HomeAtlas nicht: kein Löschen, keine Konfiguration, kein hartes Ausschalten. „Stoppen“ ist bei Proxmox ein geordnetes Herunterfahren.

- Docker: der lokale Socket reicht aus. Das `:ro` am Socket in der `docker-compose.yml` verhindert Schreibzugriffe über die Docker-API nicht; der Schutz ist der Haken in der Anbindung. Ein docker-socket-proxy muss `POST` und `CONTAINERS` erlauben.
- Proxmox: der Token braucht zusätzlich das Recht `VM.PowerMgmt`.
- HomeAtlas stoppt sich nicht selbst.
- Jede Aktion steht im Protokoll, auch eine abgelehnte.

Ebenso lässt sich Cloudflare schreibbar machen (Haken in der Anbindung, Token mit „DNS → Bearbeiten“): öffentliche A-, AAAA- und CNAME-Einträge anlegen und löschen, auf der Seite Dienste in der Tabellenansicht.

### MCP und Home Assistant

- **MCP-Server** unter `/mcp`: Ein KI-Assistent kann Geräte, Dienste, Patchstand und Aufgaben direkt abfragen. Einrichtung und Grenzen: [docs/mcp.md](docs/mcp.md)
- **Home Assistant**: `/api/summary` liefert eine Ampel und wenige Zahlen für REST-Sensoren. Beispiel: [docs/home-assistant.md](docs/home-assistant.md)

Beides braucht einen API-Schlüssel mit dem Recht „Lesen“.

## Typische Abläufe

- **Erster Überblick:** Netzwerke mit Subnetz anlegen → Scan → unter *Funde* übernehmen → Anbindungen einrichten → *Auto-Layout*.
- **Monitoring aufbauen:** *Überwachung → Aus Dokumentation erzeugen*, Bereiche wählen; unter *System → Benachrichtigungen* ein Ziel anlegen, z. B. ntfy mit Ruhezeit 22–7 Uhr für Smarthome.
- **DNS aufräumen:** *IPAM & DNS → DNS*: veraltete Einträge mit „auf … ändern“ korrigieren, fehlende Geräte auswählen und gesammelt anlegen.
- **Eigenen Gerätetyp:** *System → Typen & Icons verwalten → + Eigener Typ*, Icon direkt im Icon-Feld hochladen.
- **Import aus homelab-diagram:** *System → inventory.yaml importieren* (VLANs, Firewall, Switch-Ports, Geräte, Server mit Gästen und Apps, Kabel).

## Datensicherung

HomeAtlas sichert sich selbst: täglich um 3 Uhr, vor jedem `./update.sh` und vor jedem Wiederherstellen. Die Sicherungen
(Datenbank und eigene Icons als `.tar.gz`) liegen in `data/backups`, die letzten 14 bleiben. Uhrzeit, Anzahl und „Jetzt sichern“
stehen unter *System → Sicherungen* (Admin). Wer `./data` zusätzlich woanders hin sichert, hat sie dort gleich mit.

Zurückspielen:

```sh
docker compose stop
rm -f data/homeatlas.db-wal data/homeatlas.db-shm
tar -xzf data/backups/homeatlas-JJJJMMTT-HHMMSS-auto.tar.gz -C data
docker compose start
```

*System → Export (JSON)* (Admin) speichert alles: Geräte, Kabel, Racks, Netzwerke, WLANs, Anbindungen samt Zugangsdaten, Checks,
Menü-Links, Gerätetypen, eigene Icons und Einstellungen. *Export wiederherstellen* spielt ihn wieder ein und ersetzt dabei alle Daten; ältere Exporte bleiben lesbar.
Für eine vollständige Sicherung genügt auch eine Kopie von `./data` bei gestopptem Container.

## Sicherheit und Grenzen

- Zugangsdaten der Anbindungen liegen verschlüsselt in `data/homeatlas.db`. Der Schlüssel steht in `data/secret.key` oder in `HOMEATLAS_SECRET_KEY`:
  Wer das ganze Verzeichnis `data` hat, kann sie lesen. Ohne den Schlüssel sind sie nach einer Wiederherstellung neu einzutragen.
- Der JSON-Export enthält die Zugangsdaten im Klartext und ist entsprechend zu schützen.
- Für Zugriff von außen gehört ein Reverse Proxy mit TLS davor; das Sitzungs-Cookie wird dann nur noch über HTTPS gesendet.
- Der eingebundene Docker-Socket entspricht Root-Rechten auf dem Host, auch schreibgeschützt. HomeAtlas liest darüber
  nur, solange in der Docker-Anbindung das Steuern nicht freigegeben ist.
- Hochgeladene SVG-Icons werden bereinigt und mit strenger Content-Security-Policy ausgeliefert.
- Im eigenen Homelab an echten Geräten im Einsatz: OPNsense, UniFi, QNAP, Synology, IPMI/Redfish, SNMP an Switches und der
  Home-Assistant-Import. Automatische Tests laufen gegen nachgebaute Dienste und im Browser.
- Nur gegen nachgebaute Dienste geprüft: die Benachrichtigungsdienste außer Webhook und E-Mail. API-Pfade können je Version abweichen; Fehlermeldungen der Anbindungen nennen dann den betroffenen Teil.
- Service-Icons werden beim ersten Bedarf von [dashboard-icons](https://github.com/homarr-labs/dashboard-icons) geladen und in `data/icons` abgelegt.

## Herkunft

Die Idee kombiniert drei Projekte:

- **[Homelable](https://github.com/Pouzor/homelable)** – interaktiver Canvas, nmap-Scan mit Fundliste, Live-Status
- **[homelab-diagram](https://github.com/Goblinmine/homelab-diagram)** – die Optik: Ordner-Karten, Kabelbreite = Link-Geschwindigkeit,
  Trunks als helles Kabel mit dunklem Kern, Hardware-Kacheln, Container als Chips
- **[Overlook](https://github.com/bnlqn/overlook)** – der Aufbau der Überwachungs-Seite

Der Code ist eigenständig geschrieben (FastAPI + SQLite, Oberfläche ohne Build-Schritt).

## Aufbau der Oberfläche

Die Oberfläche besteht aus ES-Modulen unter `app/static/js/`, ohne Build-Schritt. `index.html` lädt `start.js`, das alle anderen in fester Reihenfolge importiert.

| Modul | Inhalt |
| --- | --- |
| `zustand.js` | gemeinsamer Zustand (`ui`), Rückrufe an später geladene Module (`hook`), Aktionsliste (`ACT`) |
| `kern.js` | Konstanten, Laden der Daten, Ansichtswechsel, Menügruppen und Reiter (`NAVGROUPS`), Helfer |
| `topologie.js`, `panel.js`, `racks-netze-funde.js`, `ueberwachung.js`, `dienste-patch-aufgaben.js`, `dashboard.js`, `system.js`, `verbindungen.js`, `isp-typen.js`, `ipam.js`, `navlinks.js` | je eine Ansicht oder ein Bereich |
| `aktionen.js` | alles, was ein Klick auf `data-act` auslöst |
| `start.js` | Ereignisse verdrahten, Anwendung laden |

Ein Modul importiert nur aus Modulen, die vor ihm stehen. Braucht ein früheres Modul eine Funktion aus einem späteren (der Kern ruft die Ansichten auf), läuft das über `hook`. In der Browser-Konsole gibt `HA` Zugriff auf Zustand und Aktionen.

Tests: `pytest tests/` für den Server, `pytest tests_ui -c tests_ui/pytest.ini` für die Oberfläche im Browser (braucht `playwright install chromium`).

## Mitarbeiten und Sicherheit

Fehler und Wünsche gern als [Issue](https://github.com/Qu3ntyn83/HomeAtlas/issues), Hinweise zum Entwickeln in [CONTRIBUTING.md](CONTRIBUTING.md).
Schwachstellen bitte wie in [SECURITY.md](SECURITY.md) beschrieben melden.

## Lizenz und Dank

[MIT](LICENSE) – Torsten Weise. Fremde Icons und Schriften mit ihren Lizenzen stehen in [THIRD_PARTY.md](THIRD_PARTY.md).

Wenn dir das Projekt hilft: [Buy Me a Coffee](https://buymeacoffee.com/quentyn83)
