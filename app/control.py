"""Steueraktionen: Container, VMs und LXC starten, stoppen, neu starten – und sonst nichts.

Erlaubt ist das nur, wenn in der jeweiligen Anbindung der Haken „Starten, Stoppen und Neustarten erlauben“ gesetzt ist.
Jede Aktion steht im Protokoll, mit Auslöser und Ergebnis. Bewusst nicht enthalten: Löschen, Ändern der Konfiguration,
hartes Ausschalten von VMs. „Stoppen“ heißt bei Proxmox geordnetes Herunterfahren.
"""
import http.client
import json
import socket
import threading
import urllib.error
import urllib.parse
import urllib.request

from fastapi import APIRouter, Body, HTTPException

from . import audit, connectors, db, vault

router = APIRouter()
ACTIONS = {"start": "Starten", "stop": "Stoppen", "restart": "Neu starten"}
OWN = ("homeatlas", "labvis")                         # sich selbst stoppt HomeAtlas nicht

for _k in ("docker", "proxmox"):
    connectors.KINDS[_k]["fields"].append(["control", "Starten, Stoppen und Neustarten erlauben", "", "check"])
connectors.KINDS["proxmox"]["help"] += (" Für Starten, Stoppen und Neustarten braucht der Token zusätzlich das Recht VM.PowerMgmt "
                                        "(zum Beispiel die Rolle „PVEVMUser“ auf /vms).")


def _on(v):
    return str(v or "").lower() in ("1", "true", "on", "yes")


def target(dev_id):
    """Gerät → (Gerät, Anbindung). Fehler mit verständlichem Text, wenn hier nichts gesteuert werden darf."""
    dev = db.one("SELECT * FROM devices WHERE id=?", (dev_id,))
    if not dev:
        raise HTTPException(404, "Gerät nicht gefunden")
    integ = db.one("SELECT * FROM integrations WHERE id=?", (dev.get("integration_id") or 0,))
    ext = dev.get("ext_id") or ""
    if not integ or not ((integ["kind"] == "docker" and ext.startswith("ctr/")) or (integ["kind"] == "proxmox" and ext.startswith("guest/"))):
        raise HTTPException(400, "Steuern geht nur bei Containern aus einer Docker-Anbindung und bei VMs und LXC aus einer Proxmox-Anbindung")
    if not integ.get("enabled"):
        raise HTTPException(400, "Die Anbindung ist ausgeschaltet")
    if not _on((integ.get("config") or {}).get("control")):
        raise HTTPException(403, "Steuern ist in dieser Anbindung nicht erlaubt (Haken „Starten, Stoppen und Neustarten erlauben“)")
    if vault.locked(integ.get("config")):
        raise HTTPException(400, vault.LOCKED_MSG)
    return dev, integ


def _unix_post(sock_path, path, timeout=60):
    conn = http.client.HTTPConnection("localhost", timeout=timeout)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    s.connect(sock_path)
    conn.sock = s
    try:
        conn.request("POST", path, headers={"Host": "docker", "Content-Length": "0"})
        r = conn.getresponse()
        return r.status, r.read().decode(errors="replace")
    finally:
        conn.close()


def docker_action(integ, dev, action, post=None):
    name = dev["ext_id"][4:]
    if action in ("stop", "restart") and any(o in name.lower() for o in OWN):
        raise HTTPException(400, "HomeAtlas stoppt sich nicht selbst. Dafür auf dem Host „docker compose restart“ verwenden.")
    url = ((integ.get("config") or {}).get("url") or "").strip().rstrip("/")
    path = f"/containers/{urllib.parse.quote(name, safe='')}/{action}" + ("?t=30" if action != "start" else "")
    if post is None:
        if url.lower() in ("", "local", "lokal") or url.startswith("unix://"):
            sock = url[7:] if url.startswith("unix://") else connectors.DOCKER_SOCK

            def post(p):
                return _unix_post(sock, p)
        else:
            def post(p):
                req = urllib.request.Request(url + p, data=b"", method="POST")
                try:
                    with connectors._OPENER.open(req, timeout=60) as r:
                        return r.status, r.read().decode(errors="replace")
                except urllib.error.HTTPError as e:
                    return e.code, e.read().decode(errors="replace")
    status, body = post(path)
    if status in (204, 304):                           # 304: war schon in diesem Zustand
        return "war bereits so" if status == 304 else "ausgeführt"
    if status == 403:
        raise RuntimeError("Docker lehnt die Aktion ab (403). Ein docker-socket-proxy muss POST und CONTAINERS erlauben.")
    if status == 404:
        raise RuntimeError("Docker kennt diesen Container nicht mehr – bitte die Anbindung abgleichen.")
    try:
        msg = json.loads(body).get("message") or body
    except ValueError:
        msg = body
    raise RuntimeError(f"Docker antwortet mit {status}: {str(msg)[:200]}")


def proxmox_action(integ, dev, action, post=None):
    c, meta = integ["config"], dev.get("meta") or {}
    vmid, node = meta.get("vmid") or dev["ext_id"][6:], meta.get("node")
    if not node:
        raise RuntimeError("Der Proxmox-Knoten dieses Gasts ist unbekannt – bitte die Anbindung abgleichen.")
    kind = "lxc" if dev.get("type") == "lxc" else "qemu"
    verb = {"start": "start", "stop": "shutdown", "restart": "reboot"}[action]
    path = f"/nodes/{urllib.parse.quote(str(node), safe='')}/{kind}/{urllib.parse.quote(str(vmid), safe='')}/status/{verb}"
    if post is None:
        scheme, host, port = connectors.endpoint(c, 8006)
        hdr = {"Authorization": f"PVEAPIToken={c['token_id']}={c['token_secret']}"}

        def post(p):
            req = urllib.request.Request(f"{scheme}://{host}:{port}/api2/json{p}", data=b"", method="POST", headers=hdr)
            try:
                with connectors._OPENER.open(req, timeout=30) as r:
                    return r.status, r.read().decode(errors="replace")
            except urllib.error.HTTPError as e:
                return e.code, (e.reason or "") + " " + e.read().decode(errors="replace")
    status, body = post(path)
    if status == 200:
        return "Auftrag angenommen"
    if status in (401, 403):
        raise RuntimeError("Proxmox lehnt die Aktion ab: Dem Token fehlt das Recht VM.PowerMgmt auf diesem Gast.")
    raise RuntimeError(f"Proxmox antwortet mit {status}: {body.strip()[:200]}")


def act(dev_id, action):
    if action not in ACTIONS:
        raise HTTPException(400, "Unbekannte Aktion (start, stop, restart)")
    dev, integ = target(dev_id)
    where = f"{connectors.KINDS[integ['kind']]['label']} {integ.get('name') or ''}".strip()
    with audit.track(where, f"{ACTIONS[action]}: {dev['name']}", {"gerät": dev["name"], "aktion": action}):
        try:
            res = (docker_action if integ["kind"] == "docker" else proxmox_action)(integ, dev, action)
        except HTTPException:
            raise
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, connectors.explain(e, connectors.KINDS[integ["kind"]]["label"]) if not isinstance(e, RuntimeError) else str(e)) from None
    threading.Timer(4, lambda: connectors.sync(integ["id"])).start()        # Zustand nachziehen, ohne die Antwort aufzuhalten
    return {"ok": True, "result": res, "device": dev["name"], "action": action}


@router.post("/api/control/{dev_id}")
def post_control(dev_id: int, d: dict = Body(...)):
    return act(dev_id, d.get("action"))
