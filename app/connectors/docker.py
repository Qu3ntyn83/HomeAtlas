"""Anbindungen: Docker."""
import http.client
import http.cookiejar
import json
import re
import socket
import subprocess
import urllib.error
import urllib.parse
import urllib.request


from .. import db, vault  # noqa: F401
from .base import *  # noqa: F401,F403
from .proxmox import *  # noqa: F401,F403


# ------------------------------------------------------------------ Docker
GENERIC = {"server", "app", "core", "backend", "web", "docker", "main", "latest", "frontend", "aio"}


def icon_from_image(image):
    parts = [p for p in image.split("@")[0].split(":")[0].split("/") if p]
    for p in reversed(parts):
        p = re.sub(r"^(docker-|lscr\.io|ghcr\.io)", "", p)
        if p and p not in GENERIC and "." not in p:
            return p.lower()
    return "docker"


DOCKER_SOCK = "/var/run/docker.sock"


def _unix_get(sock_path, path, timeout=15):
    """HTTP-GET über einen Unix-Socket (lokaler Docker)."""
    conn = http.client.HTTPConnection("localhost", timeout=timeout)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(sock_path)
    except FileNotFoundError:
        raise RuntimeError(f"Docker-Socket {sock_path} fehlt im HomeAtlas-Container. In der docker-compose.yml unter volumes "
                           f"„- /var/run/docker.sock:/var/run/docker.sock:ro“ ergänzen und „docker compose up -d“ ausführen") from None
    except PermissionError:
        raise RuntimeError(f"Kein Zugriff auf {sock_path} – der HomeAtlas-Container muss als root laufen (Standard)") from None
    except OSError as e:
        raise RuntimeError(f"Docker-Socket {sock_path} antwortet nicht ({e.strerror or e}) – läuft Docker auf dem Host?") from None
    conn.sock = s
    try:
        conn.request("GET", path, headers={"Host": "docker"})
        r = conn.getresponse()
        body = r.read()
        if r.status >= 400:
            raise RuntimeError(f"Docker: HTTP-Fehler {r.status}")
        return json.loads(body.decode())
    finally:
        conn.close()


def local_ips():
    """IPv4-Adressen des HomeAtlas-Hosts (der Container läuft im Host-Netz), die Hauptadresse zuerst."""
    out = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))                   # sendet nichts, liefert nur die Absenderadresse der Standardroute
        out.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        r = subprocess.run(["ip", "-4", "-o", "addr", "show", "scope", "global"], capture_output=True, text=True, timeout=5)
        for ln in r.stdout.splitlines():
            m = re.search(r"^\d+:\s+(\S+)\s+inet\s+([\d.]+)/", ln)
            if m and not m.group(1).startswith(("docker", "br-", "veth", "virbr", "cni", "flannel", "tailscale")) and m.group(2) not in out:
                out.append(m.group(2))
    except (OSError, subprocess.SubprocessError):
        pass
    return [i for i in out if not i.startswith("127.")]


def sync_docker(integ):
    c = integ["config"]
    url = (c.get("url") or "").strip().rstrip("/")
    local = url.lower() in ("", "local", "lokal") or url.startswith("unix://")
    parent = integ.get("device_id")
    if parent and not db.one("SELECT id FROM devices WHERE id=?", (parent,)):
        parent = None
    if local:
        sock = url[7:] if url.startswith("unix://") else DOCKER_SOCK
        get = lambda p: _unix_get(sock, p)            # noqa: E731
        info = get("/info")
        ips = local_ips()
        if not parent:
            d = next((x for x in (db.one("SELECT id FROM devices WHERE ip=?", (i,)) for i in ips) if x), None) or \
                (db.one("SELECT id FROM devices WHERE lower(name)=? OR lower(hostname)=?", ((info.get("Name") or "").lower(),) * 2) if info.get("Name") else None)
            parent = d["id"] if d else db.insert("devices", {"name": info.get("Name") or "Docker-Host", "ip": ips[0] if ips else None, "type": "server",
                                                              "icon": "docker", "vlan_id": vlan_for_ip(ips[0]) if ips else None})
        host = (db.one("SELECT ip FROM devices WHERE id=?", (parent,)) or {}).get("ip") or (ips[0] if ips else "localhost")
    else:
        pu = urllib.parse.urlparse(url)
        host = pu.hostname
        if not host:
            raise RuntimeError("Die API-URL muss mit http:// oder https:// beginnen – oder leer bleiben für den lokalen Docker")
        reach(host, pu.port or (443 if pu.scheme == "https" else 80))
        get = lambda p: _get(url + p)                 # noqa: E731
        if not parent:
            d = db.one("SELECT id FROM devices WHERE ip=?", (host,))
            parent = d["id"] if d else db.insert("devices", {"name": host, "ip": host, "type": "server", "icon": "docker",
                                                              "vlan_id": vlan_for_ip(host)})
    if parent != integ.get("device_id"):
        db.update("integrations", integ["id"], {"device_id": parent})
    seen = set()
    try:                                                   # Registry-Digests je Image, für den Vergleich mit der Registry
        digests = {im.get("Id"): [r.split("@", 1)[1] for r in im.get("RepoDigests") or [] if "@" in r] for im in get("/images/json")}
    except Exception:  # noqa: BLE001 – ein Socket-Proxy ohne Freigabe für /images soll den Abgleich nicht verhindern
        digests = {}
    for ct in get("/containers/json?all=1"):
        name = (ct.get("Names") or ["/?"])[0].lstrip("/")
        pub = sorted({p["PublicPort"] for p in ct.get("Ports", []) if p.get("PublicPort")})
        pmap = {str(p["PrivatePort"]): p["PublicPort"] for p in ct.get("Ports", []) if p.get("PublicPort") and p.get("PrivatePort") and p.get("Type", "tcp") == "tcp"}
        labels = ct.get("Labels") or {}
        running = ct.get("State") == "running"
        data = {"name": name, "type": "container", "parent_id": parent, "icon": icon_from_image(ct.get("Image", "")),
                "note": ct.get("Image", "").split("@")[0], "status": "online" if running else "offline",
                "last_seen": db.now() if running else None, "ports": pub,
                "url": f"http://{host}:{pub[0]}" if pub else None,
                "meta": {"compose": labels.get("com.docker.compose.project"), "state": ct.get("Status"),
                         "image": ct.get("Image", ""), "digests": digests.get(ct.get("ImageID")) or [], "portmap": pmap,
                         "hostnet": (ct.get("HostConfig") or {}).get("NetworkMode") == "host"}}
        _upsert(integ, f"ctr/{name}", data)
        seen.add(f"ctr/{name}")
    _prune(integ, "ctr/", seen)
    db.update("devices", parent, {"status": "online", "last_seen": db.now()})
    return f"{len(seen)} Container" + (" · lokaler Docker" if local else "")

# Alles aus diesem Modul steht den anderen Teilen der Anbindungen per "from .x import *" zur Verfügung, auch die Helfer mit Unterstrich.
__all__ = [n for n in dir() if not n.startswith("__")]
