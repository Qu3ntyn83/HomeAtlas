# HomeAtlas – Funktionen

Vollständige Übersicht, was HomeAtlas kann. Einrichtung und Betrieb stehen in der [README](README.md).

**Inhalt:** [Oberfläche](#oberfläche) · [Topologie](#topologie) · [Verbindungsarten](#verbindungsarten) · [Geräte](#geräte) · [Gerätetypen & Icons](#gerätetypen--icons) ·
[Racks](#racks) · [Netzwerke & WLAN](#netzwerke--wlan) · [IPAM & DNS](#ipam--dns) · [Internetzugang](#internetzugang) · [Überwachung](#überwachung) ·
[Updates](#updates) · [Scan & Funde](#scan--funde) · [Anbindungen](#anbindungen) · [Benutzer & Rechte](#benutzer--rechte) · [Daten & Export](#daten--export) ·
[Dienste und Namen](#dienste-und-namen) · [Patchstand](#patchstand) · [Aufgaben und Lage](#aufgaben-und-lage) · [Schreiben und Zugriff von außen](#schreiben-und-zugriff-von-außen) · [Technik](#technik) ·
[Noch nicht umgesetzt](#noch-nicht-umgesetzt)

---

## Oberfläche

- Seitenmenü links mit neun Einträgen, einklappbar auf eine Symbolleiste (wird im Browser gemerkt); auf dem Handy als Schublade
- **Zusammengehörige Seiten als Reiter** über der Seite: Übersicht (Lage, Aufgaben), Geräte (Liste, Funde, Gäste), Updates & Backups (Patchstand, Backups),
  Netz (Netzwerke, IPAM & DNS), System (Einstellungen, Anbindungen); der Zähler neuer Funde steht am Menüpunkt *Geräte* und am Reiter
- **Eigene Links im Menü** (z. B. Radarr, IPMI) mit aufklappbaren Kategorien, Reihenfolge, Icon; Adresse und Icon aus einem Gerät übernehmbar
- Unterpunkte je Netz unter *Netz*, sobald der Reiter *IPAM & DNS* offen ist
- **Auswahlfelder mit Suche** in allen Formularen ab 8 Einträgen: Tippen grenzt ein (ohne Groß-/Kleinschreibung und Akzente), Pfeiltasten, Enter, Escape;
  Mehrfachauswahlen mit Filterfeld und Zähler
- Eigenes Logo, Favicon und App-Symbol; „Zum Startbildschirm hinzufügen“ legt HomeAtlas wie eine App ab
- Aktualisiert sich alle 15 Sekunden; lädt sich nach einem Update von selbst neu
- Version und Build auf der Anmeldeseite und unter *System*

## Topologie

- Geräte als Ordner-Karten (Optik von homelab-diagram), frei verschiebbar, Zoom und Verschieben auch per Touch
- **Auto-Layout** nach Ebenen (Internet → Router/Firewall → Switch → Server …), **Einpassen**, **SVG-Export**
- VMs und Container als Chips im Host, deren Container als Zeilen; Hardware-Kacheln (CPU, RAM, Platten, Netzteile …)
- **Größe von Hand:** Bereiche und Karten mit Inhalt am Griff unten rechts ziehen; die Breite bestimmt die Spaltenzahl; zweimal antippen = automatisch
- **VLAN-Filter**, Gerätesuche springt zur Karte
- **Ansicht Normal | Räume:** je Raum eine Karte, Verbindungen zwischen Räumen; Bereiche werden dort aufgelöst, auch verschachtelte – jedes Gerät steht in seinem Raum,
  ohne eigenen Raum gilt der des nächsten übergeordneten Geräts bzw. Bereichs. Geräte an einer Bridge oder einem Host mit anderem Raum (Lampe im
  Schlafzimmer an der Bridge im Keller) stehen einzeln in ihrem Raum, VMs ohne eigenen Raum bleiben im Host
- **Bündeln:** ab drei Verbindungen gleicher Art zwischen denselben zwei Karten (Bereich, Host, Raum) eine Linie mit Zähler statt vieler Einzellinien; Klick listet die einzelnen Verbindungen, ein gewähltes Gerät zeigt seine eigene Linie, abschaltbar
- **Etagen:** Räume lassen sich Etagen zuordnen (Raumkarte anklicken oder „Etagen“ in der Raumansicht). Etagen anlegen, umbenennen,
  sortieren (oberste zuerst) und löschen. Die Raumansicht ordnet die Räume in Bändern je Etage von oben nach unten an, oben lässt sich
  auf eine Etage filtern. Etage steht auch im Geräte-Panel; Etagen und Zuordnungen sind Teil von Export und Wiederherstellung
- **Bereiche** (Gruppen), z. B. alle Lampen eines Raums; „Bereich auflösen“ löscht nichts
- **Mehrfachauswahl** (Auswählen bzw. Strg/Umschalt + Klick) mit Sammeländerung, Gruppieren, Zusammenführen, Löschen
- Statuspunkt je Gerät (online/offline/unbekannt), gelb, wenn ein Dienst des Geräts ausfällt
- Legende mit Kabelbreiten und den tatsächlich verwendeten Verbindungsarten

## Verbindungsarten

| Gruppe | Arten | Darstellung |
|---|---|---|
| Netzwerk | Kabel (Ethernet), WLAN | Kabel in VLAN-Farbe, Breite = Geschwindigkeit, Trunk hell mit dunklem Kern; WLAN gepunktet mit SSID |
| Internet | Internetzugang (WAN) | orange Doppellinie, bei Funkzugang gepunktet, beschriftet mit Zugang und Bandbreite |
| Logisch | API / Datenabfrage, logisch (VPN, Cloud) | API gestrichelt mit Pfeil vom abfragenden zum abgefragten System |
| Smarthome-Funk | Zigbee, Z-Wave, Thread, Bluetooth/BLE, DECT ULE, Homematic IP, EnOcean, 433/868 MHz, LoRa, Infrarot | gepunktet, je Art eigene Farbe und Beschriftung |
| Smarthome-Netz | Matter, MQTT | Matter strich-punktiert, MQTT gestrichelt mit Pfeil zum Broker |
| Bus | KNX, Feldbus (RS-485, Modbus, 1-Wire), USB/seriell | strich-punktiert |

- Formular zeigt nur passende Felder (Geschwindigkeit, VLAN, Trunk nur bei Kabel; SSID nur bei WLAN) und passende Beschriftungen
- **Vernetzung am Gerät** (z. B. Zigbee über die Hue Bridge) als farbige Marke am Chip; der Home-Assistant-Import setzt sie aus der Integration
- Ports an beiden Enden, Access-VLAN, Notiz

## Geräte

- Name, Typ, Netzwerk, IP, MAC, Hostname, Web-URL, Modell, System, Raum, Icon, „läuft auf / gehört zu“, Kurzbeschreibung
- **Notizen** (mehrzeilig), auf der Karte ein- und ausblendbar
- **Mehrere Adressen** je Gerät (z. B. NAS mit vier NICs): Bezeichnung und Notiz je Adresse, „Als Hauptadresse“ tauscht,
  Zustand je Adresse, online, solange eine antwortet
- **Zusammenführen** zweier Einträge (Adressen, Kabel, Kinder und Anbindungen wandern mit)
- Rack-Platz (Rack, unterste HE, Höhe)
- Knopf **IPAM** springt zur Adresse in der Adresskarte
- Abschnitte für Anbindungen, Checks, Verbindungen, enthaltene Geräte

## Gerätetypen & Icons

- 35 eingebaute Typen, darunter Server, Hypervisor, NAS, Switch, Firewall, Access Point, Client, **Smartphone, Tablet**,
  Smarthome (Lampe, Steckdose, Sensor, Thermostat, Rollladen, Türschloss, Saugroboter, Kamera, Lautsprecher, TV) und Rack-Platzhalter
- Je Typ anpassbar: **Bezeichnung, Icon, Bereich** (Netzwerk, Server, Speicher, Dienste, Smarthome, Endgeräte, Sonstiges), **Erkennung**
  (Hersteller oder Hostname enthält …), **ausblenden**; Zurücksetzen auf Standard
- **Eigene Typen** mit Vorlage („verhält sich wie“, z. B. USV wie Server → passt ins Rack); beim Löschen bekommen Geräte den Vorlagentyp
- **Eigene Icons** hochladen (SVG, PNG, WebP, JPG bis 512 KB) – auf der Typen-Seite (auch Ziehen und Ablegen) oder direkt in jedem Icon-Feld;
  SVG wird bereinigt; Name `up-…`; Verwendung je Icon sichtbar
- Service-Icons aus [dashboard-icons](https://github.com/homarr-labs/dashboard-icons) per Name, lokal zwischengespeichert

## Racks

- Racks mit beliebig vielen HE, Geräte per Ziehen umsetzen, freie HE antippen zum Einbauen
- Platzhalter: **Patchpanel** (mit Portzahl), **Rackboden** (mit den Geräten darauf), **Blende**, **Kabelführung**
- **Patchpanel-Ports beschriften:** je Port Beschriftung (Dose/Ziel), Endgerät, Switch und Switch-Port, Notiz; Port antippen oder alle als
  Liste („7: Büro 2“) bearbeiten; belegte Ports grün im Rack, Patchpanel-Port am Endgerät und am Switch sichtbar, Beschriftungen in der Suche
- Geräte ohne eigenen Raum übernehmen den Standort ihres Racks

## Netzwerke & WLAN

- VLANs mit VID, Subnetz, Gateway, Farbe, „automatisch scannen“ und Regel/Notiz
- Ansicht als Raster (IP-Belegung je Netz) oder sortierbare **Adress-Tabelle** mit Suche, Netzwerk-Filter, Mehrfachauswahl und **CSV-Export**
- **WLAN:** SSIDs mit Netz, Band, Verschlüsselung und ausstrahlenden Access Points; SSIDs als Pillen auf den AP-Karten

## IPAM & DNS

Daten aus der OPNsense (beim Abgleich der Anbindung), abgeglichen mit der Dokumentation.

- **Übersicht aller Netze:** Mini-Adresskarte, Belegung, dokumentiert/unbekannt/Konflikte/umgezogen, DHCP-Größe, nächste freie Adresse
- **Adresskarte je Netz** (bis /22 als Raster, größer als Liste): dokumentiert, nicht dokumentiert, Gateway, Reservierung, nur DNS, DHCP-Bereich,
  umgezogen, Konflikt; Klick zeigt alle Quellen (Gerät, DNS, Reservierung, Lease, ARP mit Hersteller)
- **Konflikte:** doppelte Adresse, Reservierung oder ARP mit anderer MAC, feste Adresse im DHCP-Bereich ohne Reservierung
- **Nächste freie Adresse** außerhalb des DHCP-Bereichs, mit Kopieren
- **Fehlende Netze:** Adressen, die die Firewall kennt, die aber in keinem dokumentierten Netz liegen – mit „Netz anlegen“
- **DNS-Abgleich** nach Netzen gruppiert: passt · Adresse veraltet (mit „auf … ändern“) · kein Gerät · doppelt
- **Geräte ohne DNS-Eintrag** mit Namensvorschlag, Auswahl und Sammelanlage
- **Schreiben** (nur mit Freigabe in der Anbindung): DNS-Einträge anlegen, ändern, löschen (Unbound oder Dnsmasq);
  DHCP-Reservierungen anlegen und löschen (Kea oder Dnsmasq); danach wird der Dienst neu geladen
- **ARP der Firewall:** ergänzt fehlende MAC-Adressen und Hersteller an Geräten und Funden (auch aus anderen VLANs), meldet Geräte, die unter
  einer neuen Adresse antworten („Adresse übernehmen“)

## Internetzugang

- Internet-Gerät je Leitung mit **Anschlussdaten:** Anbieter, Zugang (Glasfaser, VDSL, ADSL, Kabel, LTE, 5G, Satellit, Richtfunk), Download/Upload,
  IPv4-Art (dynamisch, statisch, CGNAT, DS-Lite), öffentliche IPv4, IPv6-Präfix, DynDNS, Modem/ONT, Kundennummer, Hotline, Laufzeit, Kosten
- Karte zeigt Anbieter, öffentliche Adresse, Zugang, Bandbreite
- **Live aus der OPNsense:** Gateway-Zustand, Latenz, Paketverlust, Prüfziel, WAN-Adresse (IPv4/IPv6), Hinweis auf NAT davor oder CGNAT;
  Gerätestatus folgt dem Gateway; bei einer Leitung und einem Gateway automatische Zuordnung
- „WAN-Verbindung anlegen“ verbindet die Leitung mit Firewall bzw. Router

## Überwachung

- **Aus Dokumentation erzeugen:** Ping je Gerät mit IP, Port-Check je bekanntem Dienst (TLS-Dienste wie Proxmox, PBS, DSM, Portainer per HTTPS statt nacktem TCP-Connect, damit sie keine abgebrochenen Handshakes protokollieren), HTTP-Check je Weboberfläche – Auswahl nach Bereich mit Vorschau
- Eigene Checks (Ping, TCP-Port, HTTP) je Gerät, Intervall je Check
- **Übersicht** nach dem Vorbild von [Overlook](https://github.com/bnlqn/overlook): was ist los, Zustand je Bereich, letzte 30 Ergebnisse,
  Verfügbarkeit 24 h, Ereignisse der Woche; Zahl der Probleme im Menü
- Problem erst nach zwei Fehlschlägen; erneute Prüfung nach 15 Sekunden; „noch nie erreichbar“ meldet nichts und lässt sich gesammelt entfernen
- **Benachrichtigungen** an beliebig viele Ziele: ntfy, Gotify, Telegram, Discord, Slack/Mattermost/Rocket.Chat, Webhook (Text oder JSON),
  E-Mail (SMTP). Je Ziel: Bereiche, nur Ausfälle/nur Wiederkehr, **Ruhezeit** (z. B. 22:00–07:00, auch nur für bestimmte Bereiche),
  Meldungen aus der Ruhezeit danach gesammelt oder gar nicht; gebündelt, Testmeldung je Ziel, letzter Fehler am Ziel sichtbar.
  Eine bisher eingetragene ntfy-/Webhook-Adresse wird beim Update als Ziel übernommen
- **Ausgefallene Checks quittieren** mit Notiz und Frist (24 Stunden, 7 Tage oder bis er wieder läuft): zählt nicht mehr als Problem, steht unter *Quittiert*,
  die Quittierung endet von selbst, sobald der Check wieder in Ordnung ist
- **Gatus-Export** der Checks
- Verlauf: Einzelergebnisse 12 Stunden, Stundenwerte 8 Tage, Ereignisse 30 Tage

## Verbindungen ins Internet

- **Weltkarte** unter *Überwachung → Verbindungen*: je Zielland ein Bogen vom eigenen Standort, Breite nach Datenmenge; Land antippen filtert die Liste
- **Liste je Server und Dienst:** Land, Betreiber (viele Adressen eines Betreibers in einer Zeile), Port mit Dienstname, Durchsatz oder Datenmenge, Zahl der Verbindungen
- **Live** aus der Zustandstabelle der OPNsense, Abfrage alle 60 Sekunden (15 bis 900 einstellbar)
- **Rückblick** über 24 Stunden, 7 und 30 Tage mit Verlaufsbalken; ein Balken greift eine Stunde oder einen Tag heraus
- **Container zugeordnet:** der Linux-Melder ab 1.5 meldet auf Docker-Hosts, welcher Container mit welchem Ziel spricht; ein dokumentierter Container
  wird als eigenes Gerät geführt, ein unbekannter als Name am Host. Ohne OPNsense sind die Melder allein die Quelle
- **Neues Land** je Gerät hervorgehoben (erstmals in den letzten 24 Stunden, nach zwei Tagen Beobachtung)
- Nur Server, Speicher und Dienste, nur Ziele im Internet; Gäste bleiben draußen
- **Geo-Daten lokal:** DB-IP Lite ohne Konto oder MaxMind GeoLite2 mit eigenem Schlüssel (verschlüsselt abgelegt), monatlich neu geladen; keine Online-Abfrage einzelner Adressen
- Ab Werk aus; verdichtete Aufbewahrung (Stunden 8 Tage, Tage bis 90 Tage, einstellbar)

## Updates
- **Firmware- und Update-Stände** aus dem, was die Geräte selbst wissen – HomeAtlas fragt keine Hersteller-Seiten ab und stößt keine Prüfung an:
  - **UniFi:** Firmware je Gateway, Switch und AP (`upgradable`, Zielversion)
  - **OPNsense:** installierte und neueste Version aus der letzten Firmware-Prüfung der Firewall (Recht „System: Firmware“)
  - **Proxmox:** ausstehende Paket-Updates je Node mit pve-manager-Version (Sys.Audit, ältere PVE: Sys.Modify)
  - **Synology:** verfügbares DSM-Update
  - **Home Assistant:** alle `update.*`-Entitäten an den übernommenen Geräten (Zigbee-, ESPHome-, Shelly-Firmware …), HA Core, OS und Add-ons am Home-Assistant-Gerät
- **Anzeige:** oranger Pfeil an Karte und Chip, Abschnitt *Updates* im Geräte-Panel (Quelle, installiert → neu, Hinweise-Link), Liste unter *Überwachung*
- **Überspringen** einer Version – meldet sich erst wieder, wenn eine neuere erscheint
- **Benachrichtigung** einmal je neuer Version über die Benachrichtigungsziele (je Ziel abschaltbar, Ruhezeiten gelten), mehrere Updates in einer Nachricht

## Scan & Funde

- Scan im festen Takt (Standard 60 Minuten) für alle Netze mit „automatisch scannen“ und von Hand je Netz: `nmap -sn`, Port-Scan (rund 50 typische Ports), Web-Titel, SNMP
- MACs auch für geroutete Netze und Geräte ohne Ping-Antwort über die ARP-Tabelle der Firewall
- Erkennung von Typ und Icon (Fingerprints + Erkennungsregeln der Gerätetypen) und **Vorschläge für passende Anbindungen**
- Bekannte Geräte werden über MAC bzw. IP wiedererkannt und bekommen ihren Online-Status
- **Funde:** übernehmen, als weitere Adresse an ein Gerät hängen, verwerfen; Suche
- **Nicht mehr gesehen:** Geräte, die seit 7–180 Tagen (wählbar) nicht mehr erreichbar waren, mit Herkunft und Zahl der Geräte darunter;
  löschen (einzeln oder alle), „Behalten“ für Saisongeräte, alte Funde gesammelt verwerfen. Nur dokumentierte Geräte ohne Sichtung zählen nicht

## Anbindungen

| Anbindung | liest | schreibt |
|---|---|---|
| **Proxmox VE** | Nodes (CPU, RAM, Version), VMs und LXC mit IP; erkennt Token ohne Rechte | VMs und LXC starten, stoppen, neu starten (mit Freigabe) |
| **Docker** | Container mit Status, Image, Compose-Projekt, Ports – lokal über den Socket oder per Socket-Proxy | Container starten, stoppen, neu starten (mit Freigabe) |
| **SNMP v2c** | Systemname, Ports mit Status, Geschwindigkeit, PVID; LLDP-Nachbarn → Kabel | – |
| **OPNsense** | VLANs und Subnetze, DNS (Unbound/Dnsmasq), DHCP (Kea/Dnsmasq/ISC), ARP, Gateways, WAN-Adressen | DNS-Einträge, DHCP-Reservierungen (mit Freigabe) |
| **Home Assistant** | Geräte ausgewählter Integrationen mit Raum, Typ, Hersteller, Modell, Status, Vernetzung; MAC-Zuordnung über Netzwerk-Tracker | – |
| **QNAP QTS / QuTS hero** | Modell, Firmware, Netzwerkkarten, CPU, RAM, Platten mit SMART, Volumes | – |
| **Synology DSM** | Modell, DSM-Version, Netzwerkkarten, CPU, RAM, Platten, Volumes mit RAID-Typ | – |
| **IPMI / Redfish** | Mainboard, BIOS/BMC-Version, Zustand, Temperaturen, Lüfter, Leistung, Netzteile; BMC-Adresse am Server | – |
| **UniFi Network** | Gateway, Switches, APs mit Modell, Firmware, Status und Uplinks (Kabel mit Ports, Mesh per WLAN); Clients → vorhandenen Geräten zugeordnet (MAC/IP) mit Kabel zum Switch-Port bzw. WLAN mit SSID zum AP; SSIDs; auf Wunsch unbekannte Clients anlegen | – |
| **Proxmox Backup Server**, **Backrest** | Stand der Sicherungen | – |
| **Dockhand** | Container, für die ein neues Abbild bereitsteht | Update anstoßen (mit Freigabe) |
| **Pi-hole v6** | lokale DNS-Einträge, CNAMEs | A- und CNAME-Einträge (mit Freigabe) |
| **Caddy** | Routen über die Admin-API | – |
| **Cloudflare DNS** | öffentliche A-, AAAA- und CNAME-Einträge | DNS-Einträge (mit Freigabe) |

- Beim Anlegen ein dokumentiertes Gerät oder einen Fund auswählen; passende Treffer markiert
- Abgleich im festen Takt (unter *System*, Standard 15 Minuten) und „Synchronisieren“ von Hand; verständliche Fehlermeldungen (Port zu, TLS, Rechte, 2FA …)
- Port 80 bzw. eine Weboberfläche ohne TLS wird erkannt
- Geräte, die eine Anbindung angelegt hat, behalten von Hand vergebene Namen

## Benutzer & Rechte

- Eigene Anmeldeseite, Benutzerkonten mit **Lesen**, **Ändern**, **Admin**; der Server prüft jede Anfrage
- scrypt-Hashes, HttpOnly-Sitzungscookie (30 Tage), Abmelden aller anderen Sitzungen beim Passwortwechsel, Sperre nach Fehlversuchen
- Ersteinrichtung über Umgebungsvariable oder im Browser
- **Login-Portal** (Authentik per Forward-Auth): Anmeldung ohne zweites Passwort, Konten entstehen beim ersten Besuch, Recht aus den Gruppen,
  Abmelden auch im Portal; nur von eingetragenen Proxy-Adressen und nie auf `/api/`

## Daten & Export

- **Export/Wiederherstellung** (Admin) als JSON: Geräte, Kabel, Racks, Netzwerke, WLANs, Anbindungen, Checks, Menü-Links, Gerätetypen,
  eigene Icons, Einstellungen; ältere Exporte bleiben einspielbar
- **Automatische Sicherungen** (Admin) unter *System*: täglich zur eingestellten Stunde, dazu vor jedem Update und vor jedem Wiederherstellen;
  Datenbank (konsistent per SQLite-Backup) und eigene Icons als `.tar.gz` in `data/backups`, Anzahl einstellbar (Standard 14), herunterladen und löschen
- **Import** einer `inventory.yaml` aus homelab-diagram
- CSV-Export der Adress-Tabelle, SVG-Export der Topologie, Gatus-YAML der Checks

## Dienste und Namen

- Seite **Dienste** als Kacheln (Startseiten-Ersatz) oder Tabelle: Name, Adresse, Gerät, erreichbar über intern / öffentlich / Proxy, Zertifikatsablauf
- Quellen (der Abgleich liest nur): Pi-hole v6 (lokale DNS-Einträge, CNAMEs), OPNsense-Overrides, Caddy-Routen, Cloudflare-DNS
- Dienste entstehen aus Caddy-Routen; der Upstream wird dem Gerät zugeordnet, bei Docker dem Container mit dem veröffentlichten Port
- **Dienste aus Docker:** Erkennt der Docker-Abgleich eine bekannte Anwendung am Image (Immich, n8n, Paperless-ngx, Jellyfin, Vaultwarden, Sonarr, Radarr, Home Assistant, Grafana und rund 50 weitere), legt er den Dienst von selbst an, mit Icon und der Adresse aus Host-IP und veröffentlichtem Port. Kommt später eine Caddy-Route für denselben Container dazu, bekommt der vorhandene Dienst deren Namen, statt dass ein zweiter entsteht
- Container, die HomeAtlas nicht kennt, stehen auf der Seite Dienste als Vorschlag („Anlegen“, „Alle anlegen“)
- **Als Dienst anlegen** im Gerätepanel von Containern, VMs, Servern und NAS: Formular ist mit Name, Icon, Adresse und Gerät vorbelegt
- Ein gelöschter automatischer Dienst bleibt gelöscht; der nächste Abgleich legt ihn nicht wieder an
- Prüfung der Kette vom Namen bis zum Dienst, Liste „Auffällig“, Meldung vor Ablauf eines Zertifikats

## Patchstand

- Seite **Patchstand**: je Rechner offene Updates, Sicherheitsupdates, Neustart, Platte, fehlgeschlagene Dienste, Alter der Meldung; dazu Firmware aus den Anbindungen
- **Linux-Melder im Minutentakt:** Platten, Last, Speicher und Dienste alle 5 Minuten; die Paketliste einmal am Tag
- **Hardware-Zustand:** SMART je Platte (Fehler, defekte Sektoren, SSD-Verschleiß, Temperatur), ZFS-Pools, Linux-RAID, wärmster Fühler; Probleme erscheinen im Patchstand und gehen als Nachricht raus
- **Hardware-Inventar** im Gerätepanel: Hersteller, Modell, Seriennummer, Mainboard, BIOS, Prozessor, Arbeitsspeicher, Platten und Netzwerkkarten mit Seriennummer und MAC
- **Verlauf** im Gerätepanel: Last, Arbeitsspeicher, Plattenbelegung und Temperaturen als Graph über 24 Stunden, 7 Tage, 30 Tage oder ein Jahr; ältere Werte werden zu Stunden- und Tageswerten verdichtet (Mittel und Höchstwert)
- **Graphen bedienbar:** Achse mit Werten, Warn- und Kritisch-Schwelle als Linie, Wert und Zeitpunkt unter dem Zeiger, Zoom durch Aufziehen eines Bereichs,
  Vergleich mit einem zweiten Gerät in derselben Kurve
- **Schwellwerte einstellbar:** Platte, Arbeitsspeicher, Last, Temperaturen und SSD-Verschleiß allgemein (Patchstand → Schwellwerte) und abweichend je Gerät; 0 schaltet eine Prüfung ab
- **Wartung:** Gerät für 1, 4 oder 24 Stunden in Wartung setzen; in der Zeit geht für das Gerät und alles, was darauf läuft, keine Nachricht raus. Besteht ein Problem danach noch, kommt die Nachricht dann
- **Quittieren:** Ein Problem im Patchstand zur Kenntnis nehmen; es zählt nicht mehr als Handlungsbedarf und erzeugt keine Aufgabe, bis es verschwindet
- **Bestätigung vor dem Alarm:** Bei Meldern im Minutentakt muss ein Problem in zwei Meldungen hintereinander stehen; eine Platte, die um die Schwelle pendelt, meldet nur einmal. SMART-Fehler, Pool-Fehler und stumme Melder warten nicht
- **Updates per Klick (Linux):** Im Patchstand „Einspielen“ und „Neu starten“. Der Melder holt den Auftrag mit seiner nächsten Meldung ab, führt ihn aus und meldet Ergebnis und Ausgabe zurück. Nur mit Freigabe auf dem Rechner selbst (`ALLOW_UPDATE=1`, `ALLOW_REBOOT=1`), nur als Admin, mit Eintrag im Schreibprotokoll
- Neustart nach dem Update je Gerät einstellbar (Standard: nur melden); bei Proxmox-Gästen auf Wunsch vorher ein Snapshot
- **Dockhand:** Anbindung liest, für welche Container ein neues Abbild bereitsteht; mit Freigabe stößt HomeAtlas das Update in Dockhand an
- **Switchports per SNMP:** je Port Durchsatz ein und aus, Auslastung, Übertragungsfehler seit dem letzten Abgleich, PoE; Gesamtbudget PoE. Probleme: Fehler über der Schwelle (Kabel: Anzahl, WLAN-Schnittstellen: Fehlerquote in Prozent), Auslastung, PoE-Budget, und ein Port ohne Link, an dem laut Doku ein Gerät hängt. Verlauf des Durchsatzes für dokumentierte Ports
- **Prozesse und Dienste:** Der Linux-Melder prüft benannte Prozesse (`WATCH_PROCS`) und systemd-Dienste (`WATCH_UNITS`); läuft einer nicht, ist das ein Problem
- **Logmuster:** Kernel-Log auf Speichermangel und Plattenfehler, dazu eigene Muster für das Journal oder Logdateien (`/etc/homeatlas-report.logs`); Treffer gehen sofort als Nachricht raus und stehen einen Tag im Zustand
- **Syslog-Empfang** (ab Werk aus) für Geräte ohne Melder: UDP, hebt nur ab einer einstellbaren Stufe auf (Standard: Warnung), ordnet Zeilen über die Absender-Adresse dem Gerät zu, begrenzte Aufbewahrung; kritische Meldungen und eigene Muster gehen als Nachricht raus. Kein Log-Archiv
- **Geräteliste** (Menü „Geräte“): alle Geräte mit Zustand in einer Zeile – ausgefallene Checks, Probleme aus Melder und Switchports, Updates, Neustart, Wartung. Gruppieren nach Typ, Bereich, Raum oder Tag; filtern nach Problemen, Updates, Wartung; Suche über Name, IP, Tag und Problemtext
- **Tags:** freie Wörter je Gerät, farbig, in der Liste und im Gerätepanel setzbar; Filter und Gruppierung nach Tag, die Suche in der Topologie findet sie
- **Eigene Bereiche:** der Bereich ergibt sich aus dem Typ, lässt sich je Gerät aber durch einen eigenen ersetzen („Medien“, „Büro“)
- **Sammelaktionen:** mehrere Geräte wählen und Tags, Typ, Bereich, Raum oder Wartung in einem Schritt setzen, oder löschen
- Aus der Geräteliste führt der Update-Hinweis direkt in den Patchstand dieses einen Geräts
- **Gäste:** Geräte, die nicht zum Haushalt gehören, als Gast kennzeichnen (Geräteliste, Gerätepanel oder direkt bei den Funden). Sie verschwinden aus Topologie, Listen, Dashboard, Aufgaben und MCP, werden nicht überwacht und melden nichts. HomeAtlas kennt sie weiter und erkennt sie wieder, statt sie erneut als Fund zu melden; unter Geräte → Gäste lassen sie sich zurückholen
- Melder-Skripte für Linux (sh) und Windows (PowerShell 5.1), Abruf direkt von HomeAtlas, Einrichtung mit einem Befehl
- API-Schlüssel mit dem Recht „Melden“: darf nur Berichte abliefern
- ausbleibende Meldung ist selbst ein Problem; Benachrichtigung je neuem Problem
- Listen „Ohne Stand“ und „Melder ohne Gerät“ mit Zuordnung

## Aufgaben und Lage

- **„Was braucht mich gerade?“** oben auf der Übersicht: *Dringend* (ausgefallene Checks mit Einordnung, ob nur der Dienst oder auch der Host weg ist; defekte Platten, Pools)
  und *Bei Gelegenheit* (Sicherheitsupdates, Neustarts und offene Updates je zusammengefasst, volle Platten mit Hochrechnung „voll in etwa n Tagen“ aus dem Verlauf der
  letzten 7 Tage, neue Funde, überfällige Aufgaben). Quittiertes, Geräte in Wartung und Gäste fehlen dort; darunter, was gerade läuft (Wartung, Update-Aufträge) und der Backup-Stand
- Quittieren und „Gerät öffnen“ direkt aus dem Lagebild; die Übersicht ist die Startseite, solange keine andere gewählt ist
- **Lage nach Bereich** (Netzwerk, Server, Speicher, Dienste, Smarthome …) auf Dashboard und Aufgabenseite: was ist nicht erreichbar, welche Checks schlagen fehl, wo ist etwas zu tun
- eigene Aufgaben, einmalig oder wiederkehrend (alle n Tage), optional an einem Gerät; Erledigen rückt wiederkehrende weiter
- abgeleitete Aufgaben aus Patchstand, Firmware und Zertifikaten, die von selbst verschwinden
- Benachrichtigung bei überfälligen Aufgaben, Vorschläge für typische Wartungsaufgaben
- Startseite je Browser wählbar (Übersicht, Topologie, Dienste, Aufgaben, Patchstand, Überwachung)

## Schreiben und Zugriff von außen

- Pi-hole: lokale A- und CNAME-Einträge anlegen und löschen, nur mit Schreib-Haken, mit Protokoll
- Assistent **Dienst veröffentlichen**: Dienst, DNS-Eintrag und Caddy-Block in einem Schritt
- MCP-Server mit lesenden und (mit Schlüssel „Ändern“) schreibenden Werkzeugen
- Kurzstatus für Home Assistant

## Technik

- Ein Docker-Container: Python 3.12, FastAPI, SQLite (WAL), Oberfläche in reinem JavaScript ohne Build-Schritt
- Die Oberfläche fragt alle 15 Sekunden mit einem Fingerabdruck nach und zeichnet nur neu, wenn sich etwas geändert hat
- nmap und net-snmp im Image; Host-Netz mit `NET_RAW` für ARP und Ping
- Daten in `./data` (Datenbank, Icon-Zwischenspeicher, hochgeladene Icons)

## Noch nicht umgesetzt

- Anbindungen für TrueNAS, Checkmk, FRITZ!Box (TR-064), Windows
