"""Anbindungen: Gemeinsames für Hosts mit Netzwerkkarten, Platten und Volumes (QNAP, Synology, IPMI)."""
import re


from .. import db, vault  # noqa: F401
from .base import *  # noqa: F401,F403
from .proxmox import *  # noqa: F401,F403
from .docker import *  # noqa: F401,F403
from .snmp import *  # noqa: F401,F403
from .opnsense import *  # noqa: F401,F403


# ------------------------------------------------------------------ gemeinsame Übernahme für NAS und BMC
def apply_host(integ, info, host, kind, vendor, icon, dtype, os_name="", url="", hw_key="hw", status="online", extra_only=False):
    """Schreibt ausgelesene Daten an ein Gerät: vorhandenes Gerät (zugeordnet, gleiche IP oder MAC) übernehmen, sonst anlegen.
    extra_only: die gelesenen Adressen gehören zu einem Nebenanschluss (BMC) und werden nie zur Hauptadresse."""
    nics = [n for n in info["nics"] if n["ip"] or n["mac"]]
    main = next((n for n in nics if n["ip"] == host), None) or next((n for n in nics if n["ip"] and n["up"]), None) or \
        next((n for n in nics if n["ip"]), None) or {"ip": host if re.match(r"^[\d.]+$", host or "") else "", "mac": "", "up": True, "name": ""}
    dev = db.one("SELECT * FROM devices WHERE id=?", (integ.get("device_id") or 0,)) or \
        db.one("SELECT * FROM devices WHERE integration_id=? AND ext_id=?", (integ["id"], kind))
    for n in [main] + nics:
        if dev:
            break
        dev = (db.one("SELECT * FROM devices WHERE ip=?", (n["ip"],)) if n.get("ip") else None) or \
            (db.one("SELECT * FROM devices WHERE lower(mac)=?", (n["mac"],)) if n.get("mac") else None)
    if not dev:
        did = db.insert("devices", {"name": info["name"] or host, "type": dtype, "icon": icon, "ip": main["ip"], "mac": main["mac"],
                                    "vlan_id": vlan_for_ip(main["ip"]), "source": kind, "integration_id": integ["id"], "ext_id": kind})
        dev = db.one("SELECT * FROM devices WHERE id=?", (did,))
    meta = dict(dev["meta"] or {})
    # weitere Netzwerkkarten als zusätzliche Adressen; vorhandene Einträge (mit Notizen) bleiben, nur der Zustand wird gepflegt
    addrs = [dict(a) for a in meta.get("addrs") or []]
    own_ip = dev.get("ip") or main["ip"]
    for n in nics:
        if not n["ip"]:
            continue
        if n["ip"] == own_ip:
            if n["up"] is not None:
                meta["up0"] = n["up"]
            if not meta.get("primary_label"):
                meta["primary_label"] = n["name"]
            continue
        ex = next((a for a in addrs if a.get("ip") == n["ip"] or (n["mac"] and (a.get("mac") or "").lower() == n["mac"])), None)
        if ex:
            ex.update(ip=n["ip"], mac=n["mac"] or ex.get("mac"), **({"up": n["up"]} if n["up"] is not None else {}))
        else:
            addrs.append({"ip": n["ip"], "mac": n["mac"], "label": n["name"], "vlan_id": vlan_for_ip(n["ip"]),
                          **({"up": n["up"]} if n["up"] is not None else {})})
    if addrs:
        meta["addrs"] = addrs
    meta[hw_key] = info["hw"]
    if not extra_only:
        meta.update(ifaces=[{"idx": n["idx"], "name": n["name"], "alias": n["ip"], "up": n["up"] if n["up"] is not None else bool(n["ip"]), "speed": n.get("speed") or "1G"} for n in nics],
                    pools=info.get("pools") or [])
    if info.get("serial"):
        meta["serial"] = info["serial"]
    upd = {"meta": meta, "last_seen": db.now()}
    if status:
        upd["status"] = status
    if os_name:
        upd["os"] = os_name
    if not dev.get("integration_id") and not extra_only:   # ein Gerät, das schon einer anderen Anbindung gehört (Proxmox), bleibt dort
        upd.update(integration_id=integ["id"], ext_id=kind)
    for k, v in (("hostname", "" if extra_only else info["name"]), ("model", info["model"]), ("vendor", vendor), ("icon", icon), ("ip", main["ip"]),
                 ("mac", main["mac"] if (dev.get("ip") or main["ip"]) == main["ip"] else ""),
                 ("url", url), ("vlan_id", vlan_for_ip(main["ip"]))):
        if v and not dev.get(k):
            upd[k] = v
    if dev["type"] in ("other", "", None) or (dtype == "nas" and dev["type"] == "server"):
        upd["type"] = dtype
    db.update("devices", dev["id"], upd)
    db.update("integrations", integ["id"], {"device_id": dev["id"]})
    return dev, nics

# Alles aus diesem Modul steht den anderen Teilen der Anbindungen per "from .x import *" zur Verfügung, auch die Helfer mit Unterstrich.
__all__ = [n for n in dir() if not n.startswith("__")]
