"""Anbindungen: lesen Systeme aus und pflegen Geräte, Kinder (VMs/Container), Ports und Kabel.

proxmox  – API-Token (read-only, Rolle PVEAuditor)
docker   – Docker-Engine-API, am besten über einen read-only docker-socket-proxy
snmp     – v2c über die net-snmp-Werkzeuge: Ports, Geschwindigkeit, PVID, LLDP-Nachbarn
opnsense – API-Key/Secret: VLANs, Subnetze, DNS, DHCP, ARP, Gateways (IPAM & DNS, Internetzugang)
"""
import ipaddress
import json
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request

from .. import db, vault

KINDS = {
    "proxmox": {"label": "Proxmox VE", "fields": [
        ["host", "Host/IP"], ["port", "Port", "8006"], ["token_id", "Token-ID (user@pve!name)"],
        ["token_secret", "Token-Secret", "", "password"]],
        "help": "Der Token braucht selbst Leserechte: Bei aktivierter „Privilege Separation“ (Standard) erbt er die Rechte des "
                "Benutzers nicht. In Proxmox unter Datacenter → Permissions → Add → API Token Permission den Pfad „/“, den Token und "
                "die Rolle „PVEAuditor“ eintragen (Propagate an). Ohne das meldet sich HomeAtlas zwar an, sieht aber keine VMs und Container."},
    "docker": {"label": "Docker", "fields": [["url", "API-URL (http://host:2375) – leer = lokaler Docker auf dem HomeAtlas-Host"]],
               "help": "Für den Docker auf dem Host, auf dem HomeAtlas selbst läuft, das Feld leer lassen: HomeAtlas liest dann über den "
                       "Docker-Socket. Dafür muss in der docker-compose.yml unter volumes die Zeile "
                       "„- /var/run/docker.sock:/var/run/docker.sock:ro“ stehen (in der aktuellen Vorlage enthalten). "
                       "Für andere Hosts die Adresse einer freigegebenen Docker-API oder eines docker-socket-proxy eintragen."},
    "dockhand": {"label": "Dockhand", "fields": [
        ["url", "Adresse von Dockhand (http://dockhand:3000)"], ["token", "API-Token (dh_…)", "", "password"],
        ["control", "Updates auslösen erlauben", "", "check"]],
        "help": "HomeAtlas liest aus Dockhand, für welche Container ein neues Abbild bereitsteht, und zeigt das im Patchstand. "
                "Mit dem Haken lässt sich das Update eines Containers aus HomeAtlas anstoßen; ausgeführt wird es von Dockhand. "
                "Das Token erzeugst du in Dockhand unter Profil → API tokens. Ohne Anmeldung in Dockhand bleibt das Feld leer."},
    "snmp": {"label": "SNMP v2c", "fields": [["host", "Host/IP"], ["community", "Community", "public", "password"]]},
    "opnsense": {"label": "OPNsense", "fields": [
        ["host", "Host/IP oder URL (https://firewall:8443)"], ["port", "Port der Weboberfläche (80 = ohne TLS)", "443"], ["key", "API-Key"],
        ["secret", "API-Secret", "", "password"], ["write", "Änderungen an DNS-Einträgen und DHCP-Reservierungen erlauben", "", "check"]],
        "help": "Liest VLANs, DNS-Einträge (Unbound oder Dnsmasq), DHCP-Leases und -Reservierungen (Kea, Dnsmasq, ISC) und die ARP-Tabelle "
                "für die Seite „IPAM & DNS“. Der API-Benutzer braucht dafür Leserechte auf diese Seiten; zum Anlegen und Ändern "
                "zusätzlich Schreibrechte und den Haken unten. Ohne TLS (Port 80) gehen API-Schlüssel unverschlüsselt durchs Netz."},
    "qnap": {"label": "QNAP QTS / QuTS hero", "fields": [
        ["host", "Host/IP oder URL (https://nas:443)"], ["port", "Port der Weboberfläche", "443"], ["user", "Benutzer (Administratorgruppe)"],
        ["password", "Passwort", "", "password"]],
        "help": "QTS kennt keine API-Schlüssel – HomeAtlas meldet sich mit einem Benutzer an. Lege dafür am NAS einen eigenen Benutzer an "
                "(Systemsteuerung → Benutzer), Gruppe „administrators“, ohne zweistufige Anmeldung, mit langem Zufallspasswort und "
                "ohne Zugriff auf Freigaben. HomeAtlas liest nur und meldet sich nach jedem Abruf wieder ab."},
    "synology": {"label": "Synology DSM", "fields": [
        ["host", "Host/IP oder URL (https://nas:5001)"], ["port", "Port der Weboberfläche", "5001"], ["user", "Benutzer (Administratorgruppe)"],
        ["password", "Passwort", "", "password"]],
        "help": "DSM kennt keine API-Schlüssel – HomeAtlas meldet sich mit einem Benutzer an. Lege dafür in DSM einen eigenen Benutzer an "
                "(Systemsteuerung → Benutzer & Gruppe), Gruppe „administrators“, ohne 2-Faktor-Authentifizierung, mit langem Zufallspasswort, "
                "ohne Zugriff auf Freigaben und unter „Anwendungen“ nur DSM erlaubt. HomeAtlas liest nur und meldet sich nach jedem Abruf wieder ab."},
    "ipmi": {"label": "IPMI / Redfish (Supermicro, iDRAC, iLO)", "fields": [
        ["host", "Adresse des BMC (IPMI-Anschluss)"], ["port", "Port", "443"], ["user", "Benutzer", "ADMIN"], ["password", "Passwort", "", "password"]],
        "help": "Liest über Redfish, die HTTPS-Schnittstelle des BMC. Lege im IPMI einen eigenen Benutzer mit der Stufe „Operator“ oder "
                "„ReadOnly“ an. Bei „Gehört zu Gerät“ den Server wählen, zu dem der BMC gehört – die IPMI-Adresse wird dann dessen "
                "zusätzliche Adresse. Ältere Boards (z. B. Supermicro X10) brauchen dafür eine aktuelle BMC-Firmware."},
    "unifi": {"label": "UniFi Network", "fields": [
        ["host", "Adresse der Konsole/des Controllers (https://192.168.1.1)"], ["port", "Port (leer = automatisch: 443, 8443, 11443)"],
        ["site", "Standort-ID", "default"], ["api_key", "API-Key (nur UniFi OS: Konsole oder UniFi OS Server)", "", "password"],
        ["user", "oder: lokaler Benutzer"], ["password", "Passwort", "", "password"],
        ["clients", "Unbekannte Clients als Geräte anlegen (Bereich „UniFi-Clients“)", "", "check"]],
        "help": "UniFi-Konsole (UDM, UCG, Cloud Key): Port 443. UniFi OS Server: 11443. Selbst betriebene Network Application "
                "(z. B. im Docker): Port 8443 – nicht 8080, das ist nur der Inform-Port der Geräte. Leer lassen probiert alle drei. "
                "Die selbst betriebene Network Application kennt keine API-Keys: dort einen lokalen Benutzer nehmen. "
                "Liest Access Points, Switches und Gateway mit ihren Uplinks sowie die verbundenen Clients. Clients werden vorhandenen "
                "Geräten über MAC oder IP zugeordnet und bekommen ihre Verbindung: per Kabel mit Switch-Port, per WLAN mit SSID zum "
                "Access Point. Unter UniFi OS am besten einen API-Key nehmen (Network → Einstellungen → Control Plane → Integrationen). "
                "Sonst einen lokalen Benutzer anlegen (Einstellungen → Admins & Benutzer, „Nur lokaler Zugriff“, Rolle „Nur ansehen“); "
                "Ubiquiti-Konten mit Zwei-Faktor gehen nicht. "
                "Von Hand dokumentierte Verbindungen haben Vorrang."},
    "homeassistant": {"label": "Home Assistant", "fields": [
        ["host", "URL (http://homeassistant:8123, neu installiertes HA OS ab 2026.8 ohne Port)"], ["token", "Langlebiges Zugriffstoken", "", "password"]]},
}
PALETTE = ["#58a6ff", "#f0883e", "#bc8cff", "#3fb950", "#e3b341", "#39c5cf", "#f85149", "#ff7b72", "#a5d6ff"]
_CTX = ssl.create_default_context()
_CTX.check_hostname = False
_CTX.verify_mode = ssl.CERT_NONE

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=_CTX))


vault.SECRET_KEYS |= {f[0] for k in KINDS.values() for f in k["fields"] if len(f) > 3 and f[3] == "password"}


def _get(url, headers=None, timeout=15):
    req = urllib.request.Request(url, headers=headers or {})
    with _OPENER.open(req, timeout=timeout) as r:      # direkt, ohne Proxy aus der Umgebung – Ziele liegen im LAN
        return json.loads(r.read().decode())


def reach(host, port, timeout=4):
    """Prüft vorab, ob der Port überhaupt antwortet – damit die Fehlermeldung sagt, woran es liegt."""
    try:
        socket.create_connection((host, int(port)), timeout=timeout).close()
    except socket.timeout:
        raise RuntimeError(f"Keine Antwort von {host}:{port}. Stimmen Adresse und Port, und erlaubt die Firewall "
                           f"den Zugriff vom HomeAtlas-Host auf diesen Port?") from None
    except ConnectionRefusedError:
        raise RuntimeError(f"{host}:{port} lehnt die Verbindung ab – dort läuft kein Dienst. "
                           f"Stimmt der Port?") from None
    except OSError as e:
        raise RuntimeError(f"{host}:{port} nicht erreichbar ({e.strerror or e})") from None


def explain(e, what="API"):
    """Macht aus technischen Ausnahmen eine Meldung, mit der man etwas anfangen kann."""
    if isinstance(e, urllib.error.HTTPError):
        return {401: f"{what}: Anmeldung abgelehnt (401) – Schlüssel/Token prüfen",
                403: f"{what}: Zugriff verweigert (403) – dem Benutzer fehlen die Rechte",
                404: f"{what}: Adresse nicht gefunden (404) – Version der Gegenstelle zu alt oder Pfad anders"
                }.get(e.code, f"{what}: HTTP-Fehler {e.code}")
    if isinstance(e, urllib.error.URLError):
        r = e.reason
        if isinstance(r, (socket.timeout, TimeoutError)) or "timed out" in str(r):
            return f"{what}: Zeitüberschreitung – die Gegenstelle antwortet nicht rechtzeitig"
        if isinstance(r, ssl.SSLError):
            return f"{what}: TLS-Fehler – spricht der Port wirklich HTTPS? ({r.reason or r})"
        return f"{what}: {r}"
    if isinstance(e, (socket.timeout, TimeoutError)):
        return f"{what}: Zeitüberschreitung – die Gegenstelle antwortet nicht rechtzeitig"
    if isinstance(e, KeyError):
        return f"Einstellung fehlt: {e.args[0]}"
    return str(e)


def endpoint(cfg, default_port, scheme="https"):
    """host darf auch eine ganze URL sein (https://fw.lan:8443) – liefert (schema, host, port)."""
    raw = (cfg.get("host") or "").strip()
    if "://" in raw:
        u = urllib.parse.urlparse(raw)
        return u.scheme, u.hostname, u.port or cfg.get("port") or (443 if u.scheme == "https" else 80)
    host, _, p = raw.partition(":")
    port = p or cfg.get("port") or default_port
    if str(port).strip() == "80":                    # Port 80 ist unverschlüsselt – auch ohne http:// davor
        scheme = "http"
    return scheme, host, port


def vlan_for_ip(ip):
    try:
        a = ipaddress.ip_address(ip)
    except (ValueError, TypeError):
        return None
    for v in db.q("SELECT id, subnet FROM vlans WHERE subnet IS NOT NULL AND subnet<>''"):
        try:
            if a in ipaddress.ip_network(v["subnet"], strict=False):
                return v["id"]
        except ValueError:
            pass
    return None


def _upsert(integ, ext_id, data, adopt_ip=None, adopt_name=None, adopt_mac=None):
    """Gerät dieser Anbindung anlegen/aktualisieren; vorhandene (gescannte) Geräte werden übernommen."""
    dev = db.one("SELECT * FROM devices WHERE integration_id=? AND ext_id=?", (integ["id"], ext_id))
    adopted = not dev
    if not dev and adopt_mac:
        dev = db.one("SELECT * FROM devices WHERE lower(mac)=lower(?) AND integration_id IS NULL", (adopt_mac,))
    if not dev and adopt_ip:
        dev = db.one("SELECT * FROM devices WHERE ip=? AND integration_id IS NULL", (adopt_ip,))
    if not dev and adopt_name:
        dev = db.one("SELECT * FROM devices WHERE lower(name)=lower(?) AND integration_id IS NULL", (adopt_name,))
    if dev:
        # dokumentierte/übernommene Geräte behalten ihre eigenen Angaben, nur Status und Technik werden gepflegt
        own = adopted or (dev["meta"] or {}).get("adopted") or dev["source"] != integ["kind"]
        keep = {"name", "icon", "note", "type", "url", "vlan_id"} if own else {"icon"}
        upd = {k: v for k, v in data.items() if v is not None and not (k in keep and dev.get(k))}
        upd["meta"] = {**(dev["meta"] or {}), **(upd.get("meta") or {}), **({"adopted": True} if own else {})}
        upd.update(integration_id=integ["id"], ext_id=ext_id)
        db.update("devices", dev["id"], upd)
        return dev["id"]
    data = {**data, "integration_id": integ["id"], "ext_id": ext_id, "source": integ["kind"]}
    if data.get("ip") and not data.get("vlan_id"):
        data["vlan_id"] = vlan_for_ip(data["ip"])
    return db.insert("devices", data)


def _prune(integ, prefix, seen):
    for d in db.q("SELECT id, ext_id FROM devices WHERE integration_id=? AND ext_id LIKE ?", (integ["id"], prefix + "%")):
        if d["ext_id"] not in seen:
            db.delete_device(d["id"])

# Alles aus diesem Modul steht den anderen Teilen der Anbindungen per "from .x import *" zur Verfügung, auch die Helfer mit Unterstrich.
__all__ = [n for n in dir() if not n.startswith("__")]
