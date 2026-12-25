"""Anbindungen: OPNsense."""
import base64
import ipaddress
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request


from .. import db, vault  # noqa: F401
from .base import *  # noqa: F401,F403
from .proxmox import *  # noqa: F401,F403
from .docker import *  # noqa: F401,F403
from .snmp import *  # noqa: F401,F403


# ------------------------------------------------------------------ OPNsense
class OpnClient:
    """Zugang zur OPNsense-API. Befehle werden in der neuen Schreibweise (search_host_override) aufgerufen; ältere
    Versionen kennen nur camelCase (searchHostOverride) – darauf wird bei 404 ausgewichen."""

    def __init__(self, c):
        scheme, host, port = endpoint(c, 443)
        if not c.get("key") or not c.get("secret"):
            raise RuntimeError("API-Key und API-Secret fehlen (OPNsense: System → Zugang → Benutzer → API-Schlüssel)")
        reach(host, port)
        self.hdr = {"Authorization": "Basic " + base64.b64encode(f"{c['key'].strip()}:{c['secret'].strip()}".encode()).decode(),
                    "Accept": "application/json"}
        if scheme == "https" and "://" not in (c.get("host") or ""):      # Weboberfläche ohne TLS auf einem anderen Port: selbst erkennen
            try:
                _get(f"https://{host}:{port}/api/core/firmware/status", self.hdr, timeout=8)
            except urllib.error.URLError as e:
                if isinstance(e.reason, ssl.SSLError) and not isinstance(e, urllib.error.HTTPError):
                    scheme = "http"
            except Exception:  # noqa: BLE001 – alles andere klärt der eigentliche Abruf
                pass
        self.base = f"{scheme}://{host}:{port}/api"
        self.write = str(c.get("write") or "").lower() in ("1", "true", "on", "yes")

    @staticmethod
    def _alts(path):
        seg = path.split("/")                     # ['', modul, controller, befehl, (uuid)]
        if len(seg) > 3 and "_" in seg[3]:
            camel = seg[3].split("_")[0] + "".join(w.title() for w in seg[3].split("_")[1:])
            return [path, "/".join(seg[:3] + [camel] + seg[4:])]
        return [path]

    def _req(self, path, body=None, timeout=20):
        data = json.dumps(body).encode() if body is not None else None
        h = dict(self.hdr, **({"Content-Type": "application/json"} if data is not None else {}))
        req = urllib.request.Request(self.base + path, data=data, headers=h, method="POST" if data is not None else "GET")
        with _OPENER.open(req, timeout=timeout) as r:
            raw = r.read().decode()
        return json.loads(raw) if raw.strip() else {}

    def call(self, path, body=None, timeout=20):
        err = None
        for p in self._alts(path):
            try:
                return self._req(p, body, timeout)
            except urllib.error.HTTPError as e:
                err = e
                if e.code != 404:
                    break
        raise err

    def search(self, path):
        r = self.call(path, {"current": 1, "rowCount": -1, "searchPhrase": ""})
        return r.get("rows", []) if isinstance(r, dict) else (r or [])


def sync_opnsense(integ):
    cli = OpnClient(integ["config"])
    base, hdr = cli.base, cli.hdr

    def first(*paths):
        err = None
        for p in paths:
            try:
                r = _get(base + p, hdr)
                return r.get("rows", r) if isinstance(r, dict) else r
            except urllib.error.HTTPError as e:
                err = e
                if e.code in (401, 403):            # falsche Zugangsdaten: zweiter Pfad hilft nicht
                    break
            except Exception as e:  # noqa: BLE001
                err = e
        raise RuntimeError(explain(err, "OPNsense"))

    vl = first("/interfaces/vlan_settings/search_item", "/interfaces/vlan_settings/searchItem")
    try:
        info = first("/interfaces/overview/interfaces_info", "/interfaces/overview/interfacesInfo")
    except Exception:
        info = []
    addr = {}
    for i in info if isinstance(info, list) else []:
        a = i.get("addr4") or next(iter([x.get("ipaddr") for x in i.get("ipv4", []) if x.get("ipaddr")]), None)
        if a and "/" in a:
            addr[i.get("device")] = (a, i.get("description") or i.get("identifier"))
    n = 0
    for k, v in enumerate(vl):
        vid = int(v.get("tag"))
        a, descr = addr.get(v.get("vlanif"), (None, None))
        data = {"vid": vid, "name": v.get("descr") or descr or f"VLAN {vid}"}
        if a:
            data["subnet"] = str(ipaddress.ip_interface(a).network)
            data["gateway"] = a.split("/")[0]
        ex = db.one("SELECT * FROM vlans WHERE vid=?", (vid,))
        if ex:
            db.update("vlans", ex["id"], {k2: v2 for k2, v2 in data.items() if not ex.get(k2)})
        else:
            cnt = db.one("SELECT count(*) c FROM vlans")["c"]
            db.insert("vlans", {**data, "color": PALETTE[cnt % len(PALETTE)]})
        n += 1
    from .. import ipam                                # DNS, DHCP und ARP für IPAM – Fehler dort brechen den VLAN-Abgleich nicht ab
    extra = ipam.fetch(integ, cli)
    fw = opnsense_firmware(integ, cli)
    head = f"{n} VLANs" if n else "verbunden, keine VLANs angelegt"
    return head + (" · " + extra if extra else "") + (" · " + fw if fw else "")


def opnsense_firmware_parse(r):
    """Antwort von /api/core/firmware/status → Update-Eintrag (None, wenn nichts Brauchbares drinsteht)."""
    prod = (r or {}).get("product") or {}
    inst, latest = prod.get("product_version"), prod.get("product_latest")
    if not inst and not latest:
        return None
    status = str((r or {}).get("status") or "")
    avail = status in ("update", "upgrade") or bool(inst and latest and _vkey(latest) > _vkey(inst))
    count = (r or {}).get("updates")
    try:
        count = int(count) if count not in (None, "") else None
    except (TypeError, ValueError):
        count = None
    return {"key": "opnsense:firmware", "title": "OPNsense", "installed": inst, "latest": latest or inst,
            "available": avail, "count": count}


def _vkey(v):
    """Versionsvergleich ohne Zusatzpaket: 24.7.10_1 < 24.7.11 < 26.7.11p3 < 26.7.12 < 25.1 … Vorabversionen (26.1.r1) liegen vor 26.1.1.
    Teile werden in Zahl und Text zerlegt (11p3 → 11, p, 3). „p“ ist der Patch-Stand der OPNsense und zählt wie ein Trenner,
    damit 26.7.11p3 nach 26.7.11 liegt; anderer Text (r, b, rc) sortiert vor Zahlen. Die Endmarke liegt zwischen Text und
    Zahl: 26.7.r2 < 26.7 < 26.7.1."""
    key = []
    for seg in re.split(r"[._\-]", str(v or "")):
        for tok in re.findall(r"\d+|[A-Za-z]+", seg):
            if tok.isdigit():
                key.append((1, int(tok), ""))
            elif tok.lower() != "p":
                key.append((0, 0, tok.lower()))
    return key + [(0.5, 0, "")]


def opnsense_firmware(integ, cli):
    """Stand der Firmware aus dem letzten Check der OPNsense (sie prüft selbst, HomeAtlas löst keinen Check aus)."""
    from .. import updates
    try:
        r = _get(cli.base + "/core/firmware/status", cli.hdr)
    except urllib.error.HTTPError as e:
        return "Firmware-Stand: Recht „System: Firmware“ fehlt" if e.code in (401, 403) else ""
    except Exception:  # noqa: BLE001
        return ""
    try:
        item = opnsense_firmware_parse(r)
    except Exception:  # noqa: BLE001 – ein unerwartetes Versionsformat darf den VLAN- und IPAM-Abgleich nicht abbrechen
        return "Firmware-Stand nicht lesbar"
    if not item:
        return ""
    host = endpoint(integ["config"], 443)[1]
    dev = db.one("SELECT * FROM devices WHERE id=?", (integ.get("device_id") or 0,)) or db.one("SELECT * FROM devices WHERE ip=?", (host,))
    if not dev:
        return ""
    updates.record(dev["id"], "opnsense", [item])
    return f"Firmware {item['installed']}" + (f" → {item['latest']} verfügbar" if item["available"] else " aktuell")

# Alles aus diesem Modul steht den anderen Teilen der Anbindungen per "from .x import *" zur Verfügung, auch die Helfer mit Unterstrich.
__all__ = [n for n in dir() if not n.startswith("__")]
