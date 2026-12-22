"""Dienste und Namen: welcher Dienst ist unter welchem Namen erreichbar, und stimmt die Kette?

Quellen (alle nur lesend, je Anbindung abschaltbar):
  Pi-hole v6   – lokale DNS-Einträge und CNAMEs            → interne Namen
  OPNsense     – Host-Overrides aus der vorhandenen Anbindung → interne Namen
  Caddy        – Routen der Admin-API (Host → Upstream), Ablauf der Zertifikate
  Cloudflare   – DNS-Einträge der Zone                      → externe Namen

Ein Dienst ist ein Eintrag mit Namen, Adresse und dem Gerät, auf dem er läuft. Aus Caddy-Routen
entstehen Dienste von selbst; alles Weitere (Name, Icon, Notiz, Kachel) gehört dem Nutzer.
"""
import datetime
import ipaddress
import json
import re
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request

from fastapi import APIRouter, Body, HTTPException

from . import audit, connectors, db, vault

router = APIRouter()
CERT_WARN_DAYS = 14
INTERNAL = ("pihole", "opnsense")

connectors.KINDS.update({
    "pihole": {"label": "Pi-hole (ab Version 6)", "fields": [
        ["host", "Adresse (http://pihole.lan oder IP)"], ["port", "Port der Weboberfläche", "80"],
        ["password", "App-Passwort", "", "password"],
        ["write", "Lokale DNS-Einträge anlegen und löschen erlauben", "", "check"]],
        "help": "Liest die lokalen DNS-Einträge und CNAMEs für die Seite „Dienste“. In Pi-hole unter Einstellungen → Weboberfläche / API "
                "ein App-Passwort erzeugen. Zum Schreiben braucht Pi-hole zusätzlich die Einstellung webserver.api.app_sudo, "
                "sonst darf ein App-Passwort nichts ändern."},
    "caddy": {"label": "Caddy (Reverse Proxy)", "fields": [
        ["host", "Admin-API (http://host:2019)"], ["port", "Port", "2019"],
        ["proxy", "Adresse, unter der Caddy Anfragen annimmt (leer = wie oben)"]],
        "help": "Liest die Routen (welcher Name geht an welchen Dienst) und prüft, wann die Zertifikate ablaufen. HomeAtlas ändert an Caddy nichts. "
                "Die Admin-API hat keine Anmeldung und lauscht ab Werk nur auf localhost: nur im eigenen Netz und möglichst nur für den "
                "HomeAtlas-Host freigeben."},
    "cloudflare": {"label": "Cloudflare DNS", "fields": [
        ["token", "API-Token (Zone → DNS → Lesen)", "", "password"], ["zone", "Zone (z. B. example.de, leer = alle)"],
        ["write", "Öffentliche DNS-Einträge anlegen und löschen erlauben (Token braucht dann „DNS → Bearbeiten“)", "", "check"]],
        "help": "Liest die öffentlichen DNS-Einträge. Das ist eine Abfrage ins Internet (api.cloudflare.com); wer das nicht möchte, "
                "legt die Anbindung nicht an oder schaltet sie aus."},
})
vault.SECRET_KEYS |= {"password", "token"}


# ---------------------------------------------------------------- Hilfen
def _call(method, url, body=None, headers=None, timeout=15):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json", **(headers or {})})
    with connectors._OPENER.open(req, timeout=timeout) as r:
        raw = r.read().decode() or "{}"
    try:
        return json.loads(raw)
    except ValueError:
        return {}


def _norm(name):
    return (name or "").strip().rstrip(".").lower()


def _is_ip(v):
    try:
        ipaddress.ip_address(v)
        return True
    except ValueError:
        return False


def _replace(integ, source, rows):
    """Alle Namen einer Anbindung ersetzen: was dort nicht mehr steht, gibt es nicht mehr."""
    with db.conn() as c:
        c.execute("DELETE FROM names WHERE integration_id=?", (integ["id"],))
        for name, rtype, value, meta in rows:
            c.execute("INSERT INTO names(name,rtype,value,source,integration_id,meta,seen) VALUES(?,?,?,?,?,?,?)",
                      (_norm(name), rtype, value, source, integ["id"], json.dumps(meta or {}, ensure_ascii=False), db.now()))
    return len(rows)


# ---------------------------------------------------------------- Pi-hole
class PiHole:
    """Pi-hole v6: POST /api/auth liefert eine Sitzung (sid), die als Kopfzeile X-FTL-SID mitgeht. Immer wieder abmelden,
    die Zahl der Sitzungen ist begrenzt."""
    def __init__(self, cfg):
        scheme, host, port = connectors.endpoint(cfg, 80, "http")
        if not host:
            raise ValueError("Adresse fehlt")
        connectors.reach(host, port)
        self.base, self.sid = f"{scheme}://{host}:{port}/api", None
        try:
            r = _call("POST", self.base + "/auth", {"password": cfg.get("password") or ""})
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise RuntimeError("Pi-hole: Anmeldung abgelehnt – App-Passwort prüfen") from None
            if e.code == 404:
                raise RuntimeError("Pi-hole: keine API unter /api gefunden – HomeAtlas braucht Pi-hole ab Version 6") from None
            if e.code == 429:
                raise RuntimeError("Pi-hole: zu viele Anmeldungen oder Sitzungen – kurz warten") from None
            raise
        s = r.get("session") or {}
        if not s.get("valid"):
            raise RuntimeError("Pi-hole: Anmeldung abgelehnt – App-Passwort prüfen")
        self.sid = s.get("sid")

    def call(self, method, path, body=None):
        return _call(method, self.base + path, body, {"X-FTL-SID": self.sid} if self.sid else {})

    def close(self):
        if self.sid:
            try:
                self.call("DELETE", "/auth")
            except Exception:  # noqa: BLE001 – die Sitzung läuft sonst von selbst ab
                pass
            self.sid = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def change(self, method, kind, value):
        """Einen Eintrag anlegen (PUT) oder löschen (DELETE). kind: hosts | cnameRecords, value: die Zeile wie in Pi-hole."""
        try:
            return self.call(method, f"/config/dns/{kind}/" + urllib.parse.quote(value, safe=""))
        except urllib.error.HTTPError as e:
            if e.code == 403:
                raise RuntimeError("Pi-hole lehnt die Änderung ab: Ein App-Passwort darf nur schreiben, wenn in Pi-hole "
                                   "webserver.api.app_sudo eingeschaltet ist.") from None
            if e.code == 400:
                raise RuntimeError("Pi-hole lehnt den Eintrag ab – es gibt ihn vermutlich schon.") from None
            if e.code == 404:
                raise RuntimeError("Pi-hole kennt diesen Eintrag nicht (mehr).") from None
            raise

    def records(self):
        hosts = (((self.call("GET", "/config/dns/hosts").get("config") or {}).get("dns") or {}).get("hosts")) or []
        cnames = (((self.call("GET", "/config/dns/cnameRecords").get("config") or {}).get("dns") or {}).get("cnameRecords")) or []
        return pihole_parse(hosts, cnames)


def pihole_parse(hosts, cnames):
    """hosts: 'IP name [name …]', cnameRecords: 'alias[,alias…],ziel[,ttl]' → [(name, typ, wert, meta)]."""
    out = []
    for line in hosts:
        parts = str(line).split("#")[0].split()
        if len(parts) >= 2 and _is_ip(parts[0]):
            for n in parts[1:]:
                out.append((n, "AAAA" if ":" in parts[0] else "A", parts[0], {"raw": str(line)}))
    for line in cnames:
        parts = [p.strip() for p in str(line).split(",") if p.strip()]
        if len(parts) >= 3 and parts[-1].isdigit():
            parts = parts[:-1]
        if len(parts) >= 2:
            for alias in parts[:-1]:
                out.append((alias, "CNAME", _norm(parts[-1]), {"raw": str(line)}))
    return out


def sync_pihole(integ):
    with PiHole(integ["config"]) as p:
        n = _replace(integ, "pihole", p.records())
    return f"{n} lokale Namen"


# ---------------------------------------------------------------- Caddy
def caddy_parse(cfg):
    """Caddy-JSON → [{host, upstreams:[…], kind, listen:[…]}]. Verschachtelte subroutes werden durchsucht."""
    def handlers(hs):
        ups, kinds = [], []
        for h in hs or []:
            k = h.get("handler")
            if k == "reverse_proxy":
                ups += [u.get("dial", "") for u in h.get("upstreams") or [] if u.get("dial")]
                kinds.append("proxy")
            elif k == "subroute":
                for r in h.get("routes") or []:
                    u, kk = handlers(r.get("handle"))
                    ups += u
                    kinds += kk
            elif k in ("file_server", "static_response", "php_fastcgi"):
                kinds.append({"file_server": "dateien", "static_response": "antwort", "php_fastcgi": "php"}[k])
        return ups, kinds

    out = []
    servers = (((cfg or {}).get("apps") or {}).get("http") or {}).get("servers") or {}
    for srv in servers.values():
        for route in srv.get("routes") or []:
            hosts = [h for m in route.get("match") or [] for h in m.get("host") or []]
            if not hosts:
                continue
            ups, kinds = handlers(route.get("handle"))
            for h in hosts:
                out.append({"host": _norm(h), "upstreams": list(dict.fromkeys(ups)), "kind": (kinds or ["sonstiges"])[0],
                            "listen": srv.get("listen") or []})
    return out


def cert_info(address, name, port=443, timeout=4):
    """Zertifikat, das unter (address, port) für den Namen ausgeliefert wird: Ablauf und Aussteller. None, wenn kein TLS antwortet."""
    from cryptography import x509
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE                # es geht um das Ablaufdatum, auch bei interner CA
    try:
        with socket.create_connection((address, port), timeout=timeout) as raw, ctx.wrap_socket(raw, server_hostname=name) as s:
            cert = x509.load_der_x509_certificate(s.getpeercert(binary_form=True))
    except (OSError, ValueError):
        return None
    end = cert.not_valid_after_utc
    cn = cert.issuer.get_attributes_for_oid(x509.NameOID.ORGANIZATION_NAME) or cert.issuer.get_attributes_for_oid(x509.NameOID.COMMON_NAME)
    return {"cert_until": end.timestamp(), "cert_days": (end - datetime.datetime.now(datetime.timezone.utc)).days,
            "cert_issuer": cn[0].value if cn else ""}


def _resolve(host):
    if _is_ip(host):
        return host
    try:
        return socket.gethostbyname(host)
    except OSError:
        return ""


def device_for(ip_or_host, port=None):
    """Gerät zu einer Adresse; mit Port bevorzugt den Container auf diesem Host, der den Port veröffentlicht."""
    v = _norm(ip_or_host)
    if not v or v in ("localhost", "127.0.0.1", "::1"):
        return None
    d = db.one("SELECT id FROM devices WHERE ip=? ORDER BY parent_id IS NOT NULL, id LIMIT 1", (v,)) or \
        db.one("SELECT id FROM devices WHERE lower(hostname)=? OR lower(name)=? ORDER BY id LIMIT 1", (v, v))
    if not d:
        for x in db.q("SELECT id, meta FROM devices WHERE meta LIKE ?", (f'%"{v}"%',)):
            if any(a.get("ip") == v for a in (x.get("meta") or {}).get("addrs") or [] if isinstance(a, dict)):
                d = x
                break
    if d and port:
        try:
            p = int(port)
        except (TypeError, ValueError):
            p = 0
        for kid in db.q("SELECT id, ports FROM devices WHERE parent_id=? AND type='container'", (d["id"],)):
            if p in (kid.get("ports") or []):
                return kid["id"]
    return d["id"] if d else None


def _split_dial(dial):
    host, _, port = dial.rpartition(":")
    return (host.strip("[]") or dial, port) if host else (dial, "")


def sync_caddy(integ, cert=cert_info):
    c = integ["config"]
    scheme, host, port = connectors.endpoint(c, 2019, "http")
    if not host:
        raise ValueError("Adresse der Admin-API fehlt")
    connectors.reach(host, port)
    try:
        cfg = connectors._get(f"{scheme}://{host}:{port}/config/")
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise RuntimeError("Caddy lehnt die Anfrage ab (403): Die Admin-API prüft die Herkunft. In der Caddy-Konfiguration "
                               "unter admin → origins die Adresse eintragen, über die HomeAtlas zugreift.") from None
        raise
    routes = caddy_parse(cfg)
    proxy = _resolve((c.get("proxy") or "").strip() or host)
    proxy_dev = device_for(proxy) if proxy else None
    if proxy_dev and proxy_dev != integ.get("device_id"):
        db.update("integrations", integ["id"], {"device_id": proxy_dev})
    rows, checked = [], 0
    for r in routes:
        meta = {"upstreams": r["upstreams"], "kind": r["kind"], "proxy_ip": proxy}
        if proxy and "*" not in r["host"] and checked < 60 and any(":443" in ln or ln.endswith(":https") for ln in r["listen"] or [":443"]):
            checked += 1
            meta.update(cert(proxy, r["host"]) or {})
        rows.append((r["host"], "ROUTE", ", ".join(r["upstreams"]), meta))
        _auto_service(r, proxy)
    hosts = {r["host"] for r in routes}
    for s in db.q("SELECT id, host, meta FROM services WHERE source='caddy'"):       # Route verschwunden: merken, nicht löschen
        gone = s["host"] not in hosts
        if bool((s.get("meta") or {}).get("gone")) != gone:
            db.x("UPDATE services SET meta=? WHERE id=?", ({**(s.get("meta") or {}), "gone": gone}, s["id"]))
    _replace(integ, "caddy", rows)
    return f"{len(routes)} Routen" + (f", {checked} Zertifikate geprüft" if checked else "")


def _dismissed():
    try:
        return set(json.loads(db.setting("svc_dismissed") or "[]"))
    except ValueError:
        return set()


def _dismiss(key):
    """Einen von Hand gelöschten automatischen Dienst merken, damit der nächste Abgleich ihn nicht wieder anlegt."""
    keys = sorted(_dismissed() | {key})[-2000:]
    db.x("INSERT INTO settings(key,value) VALUES('svc_dismissed',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (json.dumps(keys),))


# Bekannte Anwendungen: (Image, Anzeigename, Icon, Port im Container, Pfad). Image ohne Registry und Tag; mit "/" zählt das Ende
# des ganzen Namens, ohne nur der letzte Teil. Bewusst genau: "immich-machine-learning" oder "postgres" sind keine Dienste zum Öffnen.
APPS = [("immich-server", "Immich", "immich", 2283, ""), ("n8n", "n8n", "n8n", 5678, ""),
        ("paperless-ngx", "Paperless-ngx", "paperless-ngx", 8000, ""), ("jellyfin", "Jellyfin", "jellyfin", 8096, ""),
        ("plex", "Plex", "plex", 32400, "/web"), ("pms-docker", "Plex", "plex", 32400, "/web"),
        ("vaultwarden/server", "Vaultwarden", "vaultwarden", 80, ""), ("vaultwarden", "Vaultwarden", "vaultwarden", 80, ""),
        ("nextcloud", "Nextcloud", "nextcloud", 80, ""), ("grafana", "Grafana", "grafana", 3000, ""), ("grafana-oss", "Grafana", "grafana", 3000, ""),
        ("portainer-ce", "Portainer", "portainer", 9443, ""), ("portainer-ee", "Portainer", "portainer", 9443, ""), ("portainer", "Portainer", "portainer", 9000, ""),
        ("pihole", "Pi-hole", "pi-hole", 80, "/admin"), ("adguardhome", "AdGuard Home", "adguard-home", 3000, ""),
        ("sonarr", "Sonarr", "sonarr", 8989, ""), ("radarr", "Radarr", "radarr", 7878, ""), ("prowlarr", "Prowlarr", "prowlarr", 9696, ""),
        ("lidarr", "Lidarr", "lidarr", 8686, ""), ("readarr", "Readarr", "readarr", 8787, ""), ("bazarr", "Bazarr", "bazarr", 6767, ""),
        ("jellyseerr", "Jellyseerr", "jellyseerr", 5055, ""), ("overseerr", "Overseerr", "overseerr", 5055, ""),
        ("sabnzbd", "SABnzbd", "sabnzbd", 8080, ""), ("qbittorrent", "qBittorrent", "qbittorrent", 8080, ""), ("qbittorrent-nox", "qBittorrent", "qbittorrent", 8080, ""),
        ("home-assistant", "Home Assistant", "home-assistant", 8123, ""), ("uptime-kuma", "Uptime Kuma", "uptime-kuma", 3001, ""),
        ("gitea", "Gitea", "gitea", 3000, ""), ("forgejo", "Forgejo", "forgejo", 3000, ""), ("bookstack", "BookStack", "bookstack", 80, ""),
        ("freshrss", "FreshRSS", "freshrss", 80, ""), ("dockge", "Dockge", "dockge", 5001, ""), ("dockhand", "Dockhand", "dockhand", 3000, ""),
        ("dozzle", "Dozzle", "dozzle", 8080, ""), ("mealie", "Mealie", "mealie", 9000, ""), ("stirling-pdf", "Stirling-PDF", "stirling-pdf", 8080, ""),
        ("s-pdf", "Stirling-PDF", "stirling-pdf", 8080, ""), ("open-webui", "Open WebUI", "open-webui", 8080, ""),
        ("goauthentik/server", "Authentik", "authentik", 9000, ""), ("keycloak", "Keycloak", "keycloak", 8080, ""),
        ("nginx-proxy-manager", "Nginx Proxy Manager", "nginx-proxy-manager", 81, ""), ("frigate", "Frigate", "frigate", 5000, ""),
        ("node-red", "Node-RED", "node-red", 1880, ""), ("zigbee2mqtt", "Zigbee2MQTT", "zigbee2mqtt", 8080, ""), ("esphome", "ESPHome", "esphome", 6052, ""),
        ("syncthing", "Syncthing", "syncthing", 8384, ""), ("audiobookshelf", "Audiobookshelf", "audiobookshelf", 80, ""),
        ("navidrome", "Navidrome", "navidrome", 4533, ""), ("photoprism", "PhotoPrism", "photoprism", 2342, ""), ("code-server", "code-server", "code-server", 8443, ""),
        ("requarks/wiki", "Wiki.js", "wikijs", 3000, ""), ("searxng", "SearXNG", "searxng", 8080, ""), ("linkding", "linkding", "linkding", 9090, ""),
        ("actual-server", "Actual Budget", "actual-budget", 5006, ""), ("homarr", "Homarr", "homarr", 7575, ""), ("scrutiny", "Scrutiny", "scrutiny", 8080, ""),
        ("backrest", "Backrest", "backrest", 9898, ""), ("unifi", "UniFi Network", "unifi", 8443, ""), ("unifi-network-application", "UniFi Network", "unifi", 8443, ""),
        ("tautulli", "Tautulli", "tautulli", 8181, ""), ("changedetection.io", "changedetection.io", "changedetection", 5000, ""), ("it-tools", "IT-Tools", "it-tools", 80, "")]
HTTPS_PORTS = {443, 8443, 9443}


def app_for(image):
    """Image-Name → Eintrag aus APPS oder None. Verglichen wird der Name ohne Registry, Tag und Digest."""
    repo = (image or "").split("@")[0].lower()
    if ":" in repo.rsplit("/", 1)[-1]:
        repo = repo.rsplit(":", 1)[0]
    name = repo.rsplit("/", 1)[-1]
    return next((a for a in APPS if ("/" in a[0] and ("/" + repo).endswith("/" + a[0])) or a[0] == name), None)


def suggest(dev, devs=None):
    """Vorschlag für einen Dienst aus einem Gerät: {name, icon, url, known}.
    Container: bekannte Anwendung am Image erkannt (dann zählt deren Port, so wie er nach außen veröffentlicht ist) oder genau
    ein veröffentlichter Port. Sonst: die am Gerät hinterlegte Adresse. known heißt: Anwendung erkannt und Adresse steht fest."""
    meta = dev.get("meta") or {}
    host = dev
    while host and not host.get("ip") and host.get("parent_id"):
        host = (devs or {}).get(host["parent_id"]) or db.one("SELECT * FROM devices WHERE id=?", (host["parent_id"],))
    ip = (host or {}).get("ip") or ""
    slug = re.sub(r"[^a-z0-9]+", "-", dev["name"].lower()).strip("-")
    if dev.get("type") == "container":
        a = app_for(meta.get("image"))
        pub = dev.get("ports") or []
        port = ((meta.get("portmap") or {}).get(str(a[3])) or (a[3] if meta.get("hostnet") else None)) if a else None
        if port is None and len(pub) == 1 and not a:
            port = pub[0]
        url = f"{'https' if (a and a[3] in HTTPS_PORTS) or port in HTTPS_PORTS else 'http'}://{ip}:{port}{a[4] if a else ''}" if ip and port else ""
        return {"name": a[1] if a else dev["name"], "icon": a[2] if a else slug, "url": url or dev.get("url") or "", "known": bool(a and url)}
    return {"name": dev["name"], "icon": slug, "url": dev.get("url") or "", "known": False}


def from_device(dev, sug, source="manual"):
    key = f"docker:{dev['id']}"
    return db.x("INSERT INTO services(name,host,url,icon,device_id,source,meta) VALUES(?,?,?,?,?,?,?)",
                (sug["name"], "", sug["url"], sug["icon"], dev["id"], source, {"auto": key, "auto_url": sug["url"]} if source == "docker" else {}))


def services_from_docker(integration_id=None):
    """Nach dem Docker-Abgleich: für erkannte Anwendungen (Immich, n8n, Paperless …) entsteht von selbst ein Dienst.
    Gibt es zum Container schon einen Dienst oder wurde er von Hand gelöscht, passiert nichts."""
    gone, have, n = _dismissed(), {s["device_id"]: s for s in db.q("SELECT * FROM services WHERE device_id IS NOT NULL")}, 0
    rows = db.q("SELECT * FROM devices WHERE type='container'" + (" AND integration_id=?" if integration_id else ""), (integration_id,) if integration_id else ())
    devs = {d["id"]: d for d in db.q("SELECT * FROM devices")}
    for d in rows:
        sug = suggest(d, devs)
        if not sug["known"]:
            continue
        s = have.get(d["id"])
        if s:                                               # Port geändert: die selbst gesetzte Adresse nachziehen, eine von Hand geänderte nicht
            m = s.get("meta") or {}
            if s["source"] == "docker" and sug["url"] and s.get("url") == m.get("auto_url") and s["url"] != sug["url"]:
                db.x("UPDATE services SET url=?, meta=? WHERE id=?", (sug["url"], {**m, "auto_url": sug["url"]}, s["id"]))
            continue
        if f"docker:{d['id']}" in gone:
            continue
        from_device(d, sug, "docker")
        n += 1
    return n


def candidates():
    """Container, aus denen sich ein Dienst machen ließe und zu denen es noch keinen gibt: eine Adresse zum Öffnen muss feststehen."""
    have = {s["device_id"] for s in db.q("SELECT device_id FROM services WHERE device_id IS NOT NULL")}
    devs = {d["id"]: d for d in db.q("SELECT * FROM devices")}
    out = []
    for d in devs.values():
        if d["id"] in have or d.get("type") != "container":
            continue
        sug = suggest(d, devs)
        if sug["url"]:
            p = devs.get(d.get("parent_id"))
            out.append({"device_id": d["id"], "device": d["name"], "on": p["name"] if p else None, **sug})
    return sorted(out, key=lambda c: (not c["known"], c["name"].lower()))


def _auto_service(route, proxy):
    """Aus einer Route wird ein Dienst. Was der Nutzer daran geändert hat (Name, Icon, Gerät von Hand), bleibt."""
    host = route["host"]
    if "*" in host or f"caddy:{host}" in _dismissed():
        return
    up_host, up_port = _split_dial(route["upstreams"][0]) if route["upstreams"] else ("", "")
    target = proxy if up_host in ("localhost", "127.0.0.1", "::1", "") and route["upstreams"] else up_host
    dev = device_for(target, up_port) if target else None
    s = db.one("SELECT * FROM services WHERE host=? ORDER BY source='caddy' DESC LIMIT 1", (host,))
    if not s:
        d = db.one("SELECT * FROM services WHERE device_id=? AND source='docker' AND coalesce(host,'')='' ORDER BY id LIMIT 1", (dev,)) if dev else None
        if d:                                               # den Dienst gibt es schon aus Docker: er bekommt jetzt seinen Namen im Netz
            m = d.get("meta") or {}
            url = "https://" + host if d.get("url") == m.get("auto_url") else d["url"]
            db.x("UPDATE services SET host=?, url=?, source='caddy', meta=? WHERE id=?", (host, url, {**m, "auto_device": dev, "auto_url": url}, d["id"]))
            return
        label = host.split(".")[0]
        db.x("INSERT INTO services(name,host,url,icon,device_id,source,meta) VALUES(?,?,?,?,?,?,?)",
             (label[:1].upper() + label[1:], host, "https://" + host, label, dev, "caddy", {"auto_device": dev}))
    elif s["source"] == "caddy":
        m = s.get("meta") or {}
        if dev and (s["device_id"] is None or s["device_id"] == m.get("auto_device")) and s["device_id"] != dev:
            db.x("UPDATE services SET device_id=?, meta=? WHERE id=?", (dev, {**m, "auto_device": dev}, s["id"]))


# ---------------------------------------------------------------- Cloudflare
CF = "https://api.cloudflare.com/client/v4"


def cloudflare_parse(records, zone, zone_id=None):
    return [(r.get("name"), r.get("type"), r.get("content"), {"proxied": bool(r.get("proxied")), "zone": zone, "zone_id": zone_id, "record_id": r.get("id")})
            for r in records if r.get("type") in ("A", "AAAA", "CNAME") and r.get("name")]


def sync_cloudflare(integ, get=None):
    c = integ["config"]
    if not c.get("token"):
        raise ValueError("API-Token fehlt")
    hdr = {"Authorization": "Bearer " + c["token"].strip()}
    get = get or (lambda path: _call("GET", CF + path, headers=hdr, timeout=20))
    want = _norm(c.get("zone"))
    zones = (get("/zones?per_page=50" + ("&name=" + urllib.parse.quote(want) if want else "")).get("result")) or []
    if not zones:
        raise RuntimeError("Cloudflare: keine Zone gefunden – Zonenname und Rechte des Tokens prüfen")
    rows = []
    for z in zones[:10]:
        for page in range(1, 11):
            r = get(f"/zones/{z['id']}/dns_records?per_page=100&page={page}")
            rows += cloudflare_parse(r.get("result") or [], z.get("name"), z.get("id"))
            if page >= ((r.get("result_info") or {}).get("total_pages") or 1):
                break
    return f"{_replace(integ, 'cloudflare', rows)} öffentliche Einträge in {len(zones[:10])} Zone(n)"


_docker_sync = connectors.SYNC["docker"]


def sync_docker_with_services(integ):
    status = _docker_sync(integ)
    n = services_from_docker(integ["id"])
    return status + (f" · {n} neue{'r' if n == 1 else ''} Dienst{'e' if n != 1 else ''}" if n else "")


connectors.SYNC.update({"pihole": sync_pihole, "caddy": sync_caddy, "cloudflare": sync_cloudflare, "docker": sync_docker_with_services})


# ---------------------------------------------------------------- Auswertung
def all_names():
    rows = db.q("SELECT * FROM names ORDER BY name, source")
    try:                                                   # Host-Overrides aus der vorhandenen OPNsense-Anbindung
        from . import ipam
        integ, snap = ipam._source()
        for r in (snap or {}).get("dns", []) if integ and integ.get("enabled") else []:
            n = _norm(".".join(x for x in (r.get("hostname"), r.get("domain")) if x))
            if n and r.get("ip"):
                rows.append({"id": None, "name": n, "rtype": "A", "value": r["ip"], "source": "opnsense",
                             "integration_id": integ["id"], "meta": {}, "seen": snap.get("fetched")})
    except Exception:  # noqa: BLE001 – die Seite funktioniert auch ohne OPNsense
        pass
    for r in rows:
        if isinstance(r.get("meta"), str):
            try:
                r["meta"] = json.loads(r["meta"] or "{}")
            except ValueError:
                r["meta"] = {}
    return rows


def _match(name, pattern):
    return pattern == name or (pattern.startswith("*.") and name.endswith(pattern[1:]) and name.count(".") == pattern.count("."))


def overview():
    names = all_names()
    devs = {d["id"]: d for d in db.q("SELECT id, name, ip, status, meta FROM devices")}
    by_ip = {}
    for d in devs.values():
        for ip in [d.get("ip")] + [a.get("ip") for a in (d.get("meta") or {}).get("addrs") or [] if isinstance(a, dict)]:
            if ip:
                by_ip.setdefault(ip, d["id"])
    routes = [n for n in names if n["rtype"] == "ROUTE"]
    proxy_ips = {r["meta"].get("proxy_ip") for r in routes if r["meta"].get("proxy_ip")}
    internal = [n for n in names if n["source"] in INTERNAL]
    external = [n for n in names if n["source"] == "cloudflare"]
    kinds = {i["kind"] for i in db.q("SELECT kind FROM integrations WHERE enabled=1")}
    have_internal = bool(kinds & {"pihole", "opnsense"})

    def target(n, depth=0):
        """Wohin zeigt der Name am Ende (CNAMEs innerhalb derselben Quelle auflösen)?"""
        if n["rtype"] != "CNAME" or depth > 5:
            return n["value"]
        nxt = next((x for x in names if x["source"] == n["source"] and x["name"] == n["value"] and x["rtype"] != "ROUTE"), None)
        return target(nxt, depth + 1) if nxt else n["value"]

    services, used = [], set()
    for s in db.q("SELECT * FROM services ORDER BY sort, name COLLATE NOCASE"):
        host = _norm(s.get("host"))
        route = next((r for r in routes if host and _match(host, r["name"])), None)
        ins = [n for n in internal if host and _match(host, n["name"])]
        exs = [n for n in external if host and _match(host, n["name"])]
        used |= {id(n) for n in ins + exs + ([route] if route else [])}
        d = devs.get(s.get("device_id"))
        meta = (route or {}).get("meta") or {}
        notes = []
        if s["source"] == "caddy" and (s.get("meta") or {}).get("gone"):
            notes.append("In Caddy gibt es keine Route mehr für diesen Namen.")
        if route and have_internal and not ins:
            notes.append("Kein interner DNS-Eintrag: im eigenen Netz löst der Name nur auf, wenn er öffentlich eingetragen ist.")
        if route and ins and proxy_ips and not any(target(n) in proxy_ips for n in ins):
            notes.append("Der interne DNS-Eintrag zeigt nicht auf den Reverse Proxy (" + ", ".join(sorted({target(n) for n in ins})) + ").")
        if meta.get("cert_days") is not None and meta["cert_days"] < CERT_WARN_DAYS:
            notes.append("Das Zertifikat ist abgelaufen." if meta["cert_days"] < 0 else f"Das Zertifikat läuft in {meta['cert_days']} Tagen ab.")
        if route and not meta.get("upstreams") and meta.get("kind") == "proxy":
            notes.append("Die Route hat kein Ziel.")
        services.append({**{k: s.get(k) for k in ("id", "name", "host", "url", "icon", "device_id", "note", "pinned", "sort", "source")},
                         "device": d and d["name"], "status": d and d["status"],
                         "upstreams": meta.get("upstreams") or [], "route": bool(route),
                         "internal": [{"name": n["name"], "value": target(n), "source": n["source"]} for n in ins],
                         "external": [{"name": n["name"], "value": n["value"], "proxied": n["meta"].get("proxied")} for n in exs],
                         "cert_days": meta.get("cert_days"), "cert_until": meta.get("cert_until"), "cert_issuer": meta.get("cert_issuer"),
                         "notes": notes})
    rest, findings = [], []
    known_hosts = {r["name"] for r in routes}
    for n in names:
        if id(n) in used:
            continue
        t = target(n) if n["rtype"] != "ROUTE" else n["value"]
        dev = by_ip.get(t)
        row = {"name": n["name"], "rtype": n["rtype"], "value": n["value"], "target": t, "source": n["source"],
               "device_id": dev, "device": devs[dev]["name"] if dev else None, "note": ""}
        if n["source"] in INTERNAL and t in proxy_ips and not any(_match(n["name"], h) for h in known_hosts):
            row["note"] = "Zeigt auf den Reverse Proxy, dort gibt es keine Route für diesen Namen."
            findings.append(f"{n['name']}: {row['note']}")
        elif n["source"] in INTERNAL and n["rtype"] != "CNAME" and _is_ip(t) and not dev:
            row["note"] = "Zu dieser Adresse ist kein Gerät dokumentiert."
        rest.append(row)
    findings += [f"{s['name']}: {t}" for s in services for t in s["notes"]]
    pw = any(str((i.get("config") or {}).get("write") or "").lower() in ("1", "true", "on", "yes")
             for i in db.q("SELECT config FROM integrations WHERE kind='pihole' AND enabled=1"))
    cw = any(str((i.get("config") or {}).get("write") or "").lower() in ("1", "true", "on", "yes")
             for i in db.q("SELECT config FROM integrations WHERE kind='cloudflare' AND enabled=1"))
    return {"services": services, "names": rest, "findings": findings, "pihole_write": pw, "cloudflare_write": cw, "proxy": proxy_address(), "candidates": candidates(),
            "sources": {k: k in kinds for k in ("pihole", "opnsense", "caddy", "cloudflare")}}


def light():
    """Für /api/state: Dienste je Gerät, ohne Auswertung."""
    return db.q("SELECT id, name, host, url, icon, device_id, pinned FROM services ORDER BY sort, name COLLATE NOCASE")


def cert_alerts():
    """Einmal je Zertifikat und Ablaufdatum melden, wenn weniger als CERT_WARN_DAYS bleiben."""
    from . import monitor
    told = json.loads(db.setting("cert_told") or "{}")
    keep = {}
    for n in db.q("SELECT name, meta FROM names WHERE rtype='ROUTE'"):
        m = n.get("meta") or {}
        if m.get("cert_days") is None or m["cert_days"] >= CERT_WARN_DAYS:
            continue
        mark = str(int(m.get("cert_until") or 0))
        keep[n["name"]] = mark
        if told.get(n["name"]) != mark:
            monitor.queue(f"Zertifikat für {n['name']} " + ("ist abgelaufen" if m["cert_days"] < 0 else f"läuft in {m['cert_days']} Tagen ab"),
                          "other", "down")
    if keep != told:
        db.x("INSERT INTO settings(key,value) VALUES('cert_told',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (json.dumps(keep),))


# ---------------------------------------------------------------- Schreiben: Pi-hole
HOSTNAME = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$")


def _pihole(integration_id=None):
    rows = db.q("SELECT * FROM integrations WHERE kind='pihole' AND enabled=1 ORDER BY id")
    integ = next((i for i in rows if not integration_id or i["id"] == int(integration_id)), None)
    if not integ:
        raise HTTPException(400, "Keine Pi-hole-Anbindung eingerichtet")
    if str((integ.get("config") or {}).get("write") or "").lower() not in ("1", "true", "on", "yes"):
        raise HTTPException(403, "Änderungen sind in der Pi-hole-Anbindung nicht erlaubt (Haken „Lokale DNS-Einträge anlegen und löschen erlauben“)")
    if vault.locked(integ.get("config")):
        raise HTTPException(400, vault.LOCKED_MSG)
    return integ


def pihole_write(op, rtype, name, value, integration_id=None):
    """op add|del, rtype A|CNAME. Jede Änderung steht im Protokoll. Danach wird neu eingelesen."""
    integ = _pihole(integration_id)
    name, value, rtype = _norm(name), _norm(value), (rtype or "A").upper()
    if not HOSTNAME.match(name):
        raise HTTPException(400, "Ungültiger Name")
    if rtype == "CNAME":
        if (op == "add" or value) and (not HOSTNAME.match(value) or value == name):
            raise HTTPException(400, "Ein CNAME braucht einen anderen Namen als Ziel")
        kind, line = "cnameRecords", f"{name},{value}"
    elif rtype == "A":
        if (op == "add" or value) and not _is_ip(value):
            raise HTTPException(400, "Ungültige IP-Adresse")
        kind, line = "hosts", f"{value} {name}"
    else:
        raise HTTPException(400, "Nur A- und CNAME-Einträge")
    old = db.q("SELECT * FROM names WHERE integration_id=? AND name=? AND rtype!='ROUTE'", (integ["id"], name))
    if op == "add":
        if old:
            raise HTTPException(400, f"{name} gibt es in Pi-hole schon ({old[0]['rtype']} → {old[0]['value']})")
        method = "PUT"
    elif op == "del":
        rec = next((r for r in old if r["rtype"] in (rtype, "AAAA" if rtype == "A" else rtype) and (not value or r["value"] == value)), None)
        if not rec:
            raise HTTPException(404, "Eintrag nicht gefunden – bitte neu einlesen")
        line = (rec.get("meta") or {}).get("raw") or line
        if kind == "hosts" and len(line.split()) > 2 or kind == "cnameRecords" and len([p for p in line.split(",") if p and not p.isdigit()]) > 2:
            raise HTTPException(400, "Diese Zeile enthält mehrere Namen. Bitte direkt in Pi-hole ändern, damit die anderen Namen erhalten bleiben.")
        method, value = "DELETE", rec["value"]
    else:
        raise HTTPException(400, "Unbekannte Aktion")
    target = "Pi-hole " + (integ.get("name") or (integ.get("config") or {}).get("host") or "")
    with audit.track(target.strip(), ("DNS-Eintrag anlegen" if op == "add" else "DNS-Eintrag löschen"), {"name": name, "typ": rtype, "ziel": value}):
        try:
            with PiHole(integ["config"]) as p:
                p.change(method, kind, line)
                _replace(integ, "pihole", p.records())
        except HTTPException:
            raise
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, connectors.explain(e, "Pi-hole")) from None
    return {"ok": True, "name": name, "rtype": rtype, "value": value}


def cloudflare_write(op, rtype, name, value, proxied=False, call=None):
    """Öffentlichen DNS-Eintrag bei Cloudflare anlegen oder löschen. Nur mit Schreib-Haken, jede Änderung im Protokoll."""
    integ = next((i for i in db.q("SELECT * FROM integrations WHERE kind='cloudflare' AND enabled=1 ORDER BY id")), None)
    if not integ:
        raise HTTPException(400, "Keine Cloudflare-Anbindung eingerichtet")
    c = integ.get("config") or {}
    if str(c.get("write") or "").lower() not in ("1", "true", "on", "yes"):
        raise HTTPException(403, "Änderungen sind in der Cloudflare-Anbindung nicht erlaubt (Haken „Öffentliche DNS-Einträge anlegen und löschen erlauben“)")
    if vault.locked(c):
        raise HTTPException(400, vault.LOCKED_MSG)
    name, value, rtype = _norm(name), _norm(value), (rtype or "A").upper()
    if not HOSTNAME.match(name) or "." not in name:
        raise HTTPException(400, "Ungültiger Name")
    if rtype not in ("A", "AAAA", "CNAME"):
        raise HTTPException(400, "Nur A-, AAAA- und CNAME-Einträge")
    hdr = {"Authorization": "Bearer " + (c.get("token") or "").strip()}
    call = call or (lambda method, path, body=None: _call(method, CF + path, body, hdr, 20))
    old = db.q("SELECT * FROM names WHERE integration_id=? AND name=? AND rtype!='ROUTE'", (integ["id"], name))
    try:
        if op == "add":
            if rtype == "CNAME" and not HOSTNAME.match(value) or rtype != "CNAME" and not _is_ip(value):
                raise HTTPException(400, "Das Ziel passt nicht zur Art des Eintrags")
            if any(r["rtype"] == rtype and r["value"] == value for r in old):
                raise HTTPException(400, f"{name} gibt es bei Cloudflare schon")
            zones = {(r.get("meta") or {}).get("zone"): (r.get("meta") or {}).get("zone_id") for r in db.q("SELECT meta FROM names WHERE integration_id=?", (integ["id"],))}
            zone = max((z for z in zones if z and zones[z] and (name == z or name.endswith("." + z))), key=len, default=None)
            if not zone:
                raise HTTPException(400, "Zu diesem Namen ist keine Zone bekannt – erst die Anbindung abgleichen")
            with audit.track("Cloudflare " + zone, "Öffentlichen DNS-Eintrag anlegen", {"name": name, "typ": rtype, "ziel": value, "über_cloudflare": bool(proxied)}):
                call("POST", f"/zones/{zones[zone]}/dns_records", {"type": rtype, "name": name, "content": value, "proxied": bool(proxied), "ttl": 1})
        elif op == "del":
            rec = next((r for r in old if r["rtype"] == rtype and (not value or r["value"] == value)), None)
            m = (rec or {}).get("meta") or {}
            if not rec or not m.get("record_id") or not m.get("zone_id"):
                raise HTTPException(404, "Eintrag nicht gefunden – bitte neu einlesen")
            with audit.track("Cloudflare " + str(m.get("zone") or ""), "Öffentlichen DNS-Eintrag löschen", {"name": name, "typ": rtype, "ziel": rec["value"]}):
                call("DELETE", f"/zones/{m['zone_id']}/dns_records/{m['record_id']}")
        else:
            raise HTTPException(400, "Unbekannte Aktion")
    except urllib.error.HTTPError as e:
        raise HTTPException(502, "Cloudflare lehnt die Änderung ab (" + str(e.code) + "). Hat der Token das Recht „Zone → DNS → Bearbeiten“?") from None
    try:
        sync_cloudflare(integ, get=(lambda path: call("GET", path)) if call else None)
    except Exception:  # noqa: BLE001 – die Änderung ist durch; der nächste Abgleich holt den Stand nach
        pass
    return {"ok": True, "name": name, "rtype": rtype, "value": value}


def proxy_address():
    """Adresse, unter der der Reverse Proxy Anfragen annimmt – aus der Caddy-Anbindung."""
    r = db.one("SELECT meta FROM names WHERE rtype='ROUTE' AND meta LIKE '%proxy_ip%' LIMIT 1")
    if r and (r.get("meta") or {}).get("proxy_ip"):
        return r["meta"]["proxy_ip"]
    i = db.one("SELECT config FROM integrations WHERE kind='caddy' AND enabled=1 ORDER BY id LIMIT 1")
    if not i:
        return ""
    c = i["config"] or {}
    return _resolve((c.get("proxy") or "").strip() or connectors.endpoint(c, 2019, "http")[1])


def publish(d):
    """Dienst veröffentlichen: Dienst anlegen, internen DNS-Eintrag setzen und den Caddy-Block zum Einfügen liefern.
    An Caddy selbst ändert HomeAtlas nichts: Die Konfiguration gehört ins Caddyfile, sonst ist sie beim nächsten Neuladen weg."""
    host = _norm(d.get("host"))
    if not HOSTNAME.match(host) or "." not in host:
        raise HTTPException(400, "Bitte einen vollständigen Namen angeben, zum Beispiel immich.home.lan")
    dev = db.one("SELECT * FROM devices WHERE id=?", (int(d.get("device_id") or 0),))
    if not dev:
        raise HTTPException(400, "Gerät nicht gefunden")
    try:
        port = int(d.get("port") or 0)
    except (TypeError, ValueError):
        port = 0
    if not 1 <= port <= 65535:
        raise HTTPException(400, "Port zwischen 1 und 65535 angeben")
    target_dev = dev
    while target_dev and not target_dev.get("ip") and target_dev.get("parent_id"):      # Container: die Adresse hat der Host
        target_dev = db.one("SELECT * FROM devices WHERE id=?", (target_dev["parent_id"],))
    ip = (target_dev or {}).get("ip")
    if not ip:
        raise HTTPException(400, f"{dev['name']} hat keine IP-Adresse – ohne Ziel lässt sich nichts veröffentlichen")
    proxy = proxy_address()
    scheme = "https" if str(d.get("upstream_tls") or "") in ("1", "true", "on") else "http"
    upstream = ("localhost" if proxy and ip == proxy else ip) + f":{port}"
    steps = []
    s = db.one("SELECT id FROM services WHERE host=?", (host,))
    if s:
        db.x("UPDATE services SET device_id=? WHERE id=?", (dev["id"], s["id"]))
        sid = s["id"]
        steps.append({"ok": True, "text": "Dienst war schon angelegt, Gerät aktualisiert."})
    else:
        label = (d.get("name") or "").strip()[:80] or host.split(".")[0].capitalize()
        sid = db.x("INSERT INTO services(name,host,url,icon,device_id,source) VALUES(?,?,?,?,?,'manual')",
                   (label, host, ("https://" if proxy else "http://") + host + ("" if proxy else f":{port}"), host.split(".")[0], dev["id"]))
        steps.append({"ok": True, "text": f"Dienst „{label}“ in HomeAtlas angelegt."})
    dns_to = proxy or ip
    if str(d.get("dns") or "") in ("1", "true", "on", "True"):
        try:
            pihole_write("add", "A", host, dns_to)
            steps.append({"ok": True, "text": f"Pi-hole: {host} zeigt jetzt auf {dns_to}."})
        except HTTPException as e:
            steps.append({"ok": False, "text": "Pi-hole: " + str(e.detail)})
    else:
        steps.append({"ok": None, "text": f"DNS: {host} muss auf {dns_to} zeigen (nicht von HomeAtlas gesetzt)."})
    block = ""
    if proxy:
        block = f"{host} {{\n\treverse_proxy {'https://' if scheme == 'https' else ''}{upstream}\n}}\n"
        steps.append({"ok": None, "text": "Caddy: den Block unten ins Caddyfile einfügen und Caddy neu laden (caddy reload). Danach erscheint die Route beim nächsten Abgleich."})
    else:
        steps.append({"ok": None, "text": "Kein Caddy angebunden: der Name zeigt direkt auf das Gerät."})
    return {"service_id": sid, "steps": steps, "caddy_block": block, "dns_target": dns_to, "upstream": upstream}


# ---------------------------------------------------------------- API
@router.post("/api/names/pihole")
def names_pihole(d: dict = Body(...)):
    return pihole_write(d.get("op"), d.get("rtype"), d.get("name"), d.get("value"), d.get("integration_id"))


@router.post("/api/names/cloudflare")
def names_cloudflare(d: dict = Body(...)):
    return cloudflare_write(d.get("op"), d.get("rtype"), d.get("name"), d.get("value"), str(d.get("proxied") or "") in ("1", "true", "on", "True"))


@router.post("/api/services/publish")
def post_publish(d: dict = Body(...)):
    return publish(d)


@router.get("/api/services")
def get_services():
    return overview()


def _clean(data, old=None):
    out = {}
    for k in ("name", "host", "url", "icon", "note"):
        if k in data:
            out[k] = (data.get(k) or "").strip()[:300]
    if "host" in out:
        out["host"] = _norm(out["host"])
    for k in ("device_id", "pinned", "sort"):
        if k in data:
            try:
                out[k] = int(data[k]) if data[k] not in (None, "") else None
            except (TypeError, ValueError):
                raise HTTPException(400, f"Ungültiger Wert für {k}") from None
    if not old and not out.get("name"):
        raise HTTPException(400, "Der Dienst braucht einen Namen")
    if out.get("url") and not out["url"].lower().startswith(("http://", "https://")):
        raise HTTPException(400, "Die Adresse muss mit http:// oder https:// beginnen")
    if out.get("device_id") and not db.one("SELECT id FROM devices WHERE id=?", (out["device_id"],)):
        raise HTTPException(400, "Gerät nicht gefunden")
    return out


@router.post("/api/services")
def add_service(data: dict = Body(...)):
    row = _clean(data)
    if not row.get("url") and row.get("host"):
        row["url"] = "https://" + row["host"]
    cols = list(row)
    return {"id": db.x(f"INSERT INTO services({','.join(cols)}) VALUES({','.join('?' * len(cols))})", [row[k] for k in cols])}


@router.put("/api/services/{sid}")
def change_service(sid: int, data: dict = Body(...)):
    old = db.one("SELECT * FROM services WHERE id=?", (sid,))
    if not old:
        raise HTTPException(404, "Dienst nicht gefunden")
    row = _clean(data, old)
    if row:
        db.x(f"UPDATE services SET {','.join(k + '=?' for k in row)} WHERE id=?", [*row.values(), sid])
    return {"ok": True}


@router.delete("/api/services/{sid}")
def del_service(sid: int):
    s = db.one("SELECT * FROM services WHERE id=?", (sid,))
    if s and s["source"] == "caddy" and s.get("host"):
        _dismiss("caddy:" + s["host"])
    if s and s["source"] in ("docker", "caddy") and (s.get("meta") or {}).get("auto"):
        _dismiss(s["meta"]["auto"])
    db.x("DELETE FROM services WHERE id=?", (sid,))
    return {"ok": True}


@router.get("/api/services/suggest/{device_id}")
def get_suggest(device_id: int):
    """Vorbelegung für „Als Dienst anlegen“ im Gerätepanel."""
    dev = db.one("SELECT * FROM devices WHERE id=?", (device_id,))
    if not dev:
        raise HTTPException(404, "Gerät nicht gefunden")
    return suggest(dev)


@router.post("/api/services/from-devices")
def post_from_devices(d: dict = Body(...)):
    """Dienste aus Geräten anlegen: {ids: [Geräte-ID …]}. Von Hand angelegt, also unabhängig von der Liste bekannter Anwendungen."""
    want = {int(i) for i in d.get("ids") or []}
    made = []
    for c in candidates():
        if c["device_id"] in want:
            dev = db.one("SELECT * FROM devices WHERE id=?", (c["device_id"],))
            made.append(from_device(dev, c, "docker" if c["known"] else "manual"))
    return {"created": len(made), "ids": made}
