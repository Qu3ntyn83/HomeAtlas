"""Anbindungen: Proxmox VE."""
import re
import urllib.error
import urllib.parse
import urllib.request


from .. import db, vault  # noqa: F401
from .base import *  # noqa: F401,F403


# ------------------------------------------------------------------ Proxmox
def proxmox_updates(px, nn, node_id, os_name):
    """Ausstehende Paket-Updates des Nodes (Stand des letzten „apt update“ auf dem Node, HomeAtlas stößt keins an).
    Braucht Sys.Audit (ab PVE 8.4/9) bzw. Sys.Modify bei älteren Versionen."""
    from .. import updates
    try:
        pk = px(f"/nodes/{nn}/apt/update") or []
    except urllib.error.HTTPError as e:
        return "Paket-Updates: Recht fehlt (Sys.Audit, ältere PVE: Sys.Modify)" if e.code in (401, 403) else ""
    except Exception:  # noqa: BLE001
        return ""
    pm = next((p for p in pk if p.get("Package") == "pve-manager"), None)
    inst = (os_name or "").replace("Proxmox VE ", "") or None
    item = {"key": "proxmox:apt", "title": "Paket-Updates", "installed": pm.get("OldVersion") if pm else inst,
            "latest": pm.get("Version") if pm else None, "available": bool(pk), "count": len(pk)}
    updates.record(node_id, "proxmox", [item])
    return f"{len(pk)} Paket-Updates" if pk else "Pakete aktuell"


def sync_proxmox(integ):
    c = integ["config"]
    _, phost, pport = endpoint(c, 8006)
    reach(phost, pport)
    base = f"https://{phost}:{pport}/api2/json"
    hdr = {"Authorization": f"PVEAPIToken={c['token_id']}={c['token_secret']}"}

    def px(path):
        return _get(base + path, hdr)["data"]

    def rights_hint(what):
        """Ein Token ohne eigene Rechte meldet sich an, bekommt aber leere Listen – das ist von „keine Gäste“ nicht zu unterscheiden."""
        try:
            perms = px("/access/permissions")
        except Exception:  # noqa: BLE001
            perms = None
        if perms is not None and any(isinstance(v, dict) and v.get("VM.Audit") for v in perms.values()):
            return None
        tok = c.get("token_id") or ""
        return (f"Proxmox: angemeldet, aber {what}. Dem Token {tok} fehlen eigene Leserechte: Datacenter → Permissions → Add → "
                f"API Token Permission, Pfad „/“, Rolle „PVEAuditor“.")

    seen, n, apt_notes = set(), 0, []
    nodes = px("/nodes")
    if not nodes:
        raise RuntimeError(rights_hint("es kommt kein Node zurück") or "Proxmox liefert keinen Node")
    for node in nodes:
        nn = node["node"]
        nd = {"name": nn, "type": "hypervisor", "icon": "proxmox",
              "status": "online" if node.get("status") == "online" else "offline", "last_seen": db.now()}
        try:
            st = px(f"/nodes/{nn}/status")
            cpu, mem = st.get("cpuinfo", {}), st.get("memory", {})
            nd["os"] = "Proxmox VE " + (st.get("pveversion", "").split("/")[1] if "/" in st.get("pveversion", "") else "")
            nd["meta"] = {"hw": [
                {"icon": "glyph-cpu", "label": "CPU", "value": re.sub(r"\(R\)|\(TM\)|CPU ", "", cpu.get("model", "")).strip(),
                 "sub": f"{cpu.get('sockets', 1)} Sockel · {cpu.get('cores', '?')} Kerne · {cpu.get('cpus', '?')} Threads"},
                {"icon": "glyph-ram", "label": "MEMORY", "value": f"{round(mem.get('total', 0) / 2**30)} GB",
                 "sub": f"{round(mem.get('used', 0) / 2**30)} GB belegt"}]}
        except Exception:
            pass
        node_id = None
        if integ.get("device_id") and db.one("SELECT id FROM devices WHERE id=?", (integ["device_id"],)):
            first = db.one("SELECT id FROM devices WHERE integration_id=? AND ext_id LIKE 'node/%'", (integ["id"],))
            target = db.one("SELECT * FROM devices WHERE id=?", (integ["device_id"],))
            if (not first and not target["ext_id"]) or target["ext_id"] == f"node/{nn}":
                db.update("devices", target["id"], {"integration_id": integ["id"], "ext_id": f"node/{nn}"})
        node_id = _upsert(integ, f"node/{nn}", nd, adopt_name=nn)
        seen.add(f"node/{nn}")
        apt_notes.append(proxmox_updates(px, nn, node_id, nd.get("os")))
        if node.get("status") != "online":
            continue
        for kind, typ in (("qemu", "vm"), ("lxc", "container")):
            for g in px(f"/nodes/{nn}/{kind}"):
                if g.get("template"):
                    continue
                vmid, ip = g["vmid"], None
                if g.get("status") == "running":
                    try:
                        if kind == "lxc":
                            for i in px(f"/nodes/{nn}/lxc/{vmid}/interfaces"):
                                if i.get("name") != "lo" and i.get("inet"):
                                    ip = i["inet"].split("/")[0]
                                    break
                        else:
                            for i in px(f"/nodes/{nn}/qemu/{vmid}/agent/network-get-interfaces")["result"]:
                                for a in i.get("ip-addresses", []):
                                    if a.get("ip-address-type") == "ipv4" and not a["ip-address"].startswith("127."):
                                        ip = ip or a["ip-address"]
                    except Exception:
                        pass
                label = "VM" if kind == "qemu" else "CT"
                data = {"name": g.get("name") or f"{label} {vmid}", "type": typ, "parent_id": node_id, "ip": ip,
                        "status": "online" if g.get("status") == "running" else "offline",
                        "last_seen": db.now() if g.get("status") == "running" else None,
                        "note": f"{label} {vmid} · {g.get('cpus', '?')} vCPU · {round(g.get('maxmem', 0) / 2**30, 1):g} GB",
                        "meta": {"vmid": vmid, "node": nn}}
                _upsert(integ, f"guest/{vmid}", data, adopt_ip=ip, adopt_name=g.get("name"))
                seen.add(f"guest/{vmid}")
                n += 1
    if not n:
        hint = rights_hint("es kommen keine VMs und Container zurück")
        if hint:
            raise RuntimeError(hint)                # vorhandene Gäste bleiben stehen, statt als verschwunden zu gelten
    _prune(integ, "guest/", seen)
    return f"{len(nodes)} {'Node' if len(nodes) == 1 else 'Nodes'} · {n} Gäste" + "".join(" · " + a for a in dict.fromkeys(apt_notes) if a)

# Alles aus diesem Modul steht den anderen Teilen der Anbindungen per "from .x import *" zur Verfügung, auch die Helfer mit Unterstrich.
__all__ = [n for n in dir() if not n.startswith("__")]
