"""Anbindungen: Synology."""
import json
import re
import urllib.error
import urllib.parse
import urllib.request


from .. import db, vault  # noqa: F401
from .base import *  # noqa: F401,F403
from .proxmox import *  # noqa: F401,F403
from .docker import *  # noqa: F401,F403
from .snmp import *  # noqa: F401,F403
from .opnsense import *  # noqa: F401,F403
from .common import *  # noqa: F401,F403
from .qnap import *  # noqa: F401,F403


# ------------------------------------------------------------------ Synology
SYNO_ERR = {400: "Benutzer oder Passwort falsch", 401: "das Konto ist deaktiviert", 402: "dem Benutzer fehlt die Berechtigung für DSM",
            403: "für diesen Benutzer ist die 2-Faktor-Authentifizierung aktiv – dafür einen eigenen Benutzer ohne 2FA anlegen",
            404: "für diesen Benutzer ist die 2-Faktor-Authentifizierung aktiv – dafür einen eigenen Benutzer ohne 2FA anlegen",
            406: "DSM erzwingt 2-Faktor-Authentifizierung für dieses Konto – in DSM für den HomeAtlas-Benutzer ausnehmen",
            407: "DSM hat die Adresse von HomeAtlas nach Fehlversuchen gesperrt (Systemsteuerung → Sicherheit → Konto)",
            408: "das Passwort ist abgelaufen", 409: "das Passwort ist abgelaufen", 410: "das Passwort muss erst geändert werden"}
RAID = {"raid_1": "RAID 1", "raid_5": "RAID 5", "raid_6": "RAID 6", "raid_10": "RAID 10", "raid_0": "RAID 0", "basic": "Basic",
        "shr_without_disk_protect": "SHR (ohne Schutz)", "shr_with_1_disk_protect": "SHR", "shr_with_2_disk_protect": "SHR-2", "jbod": "JBOD"}


def synology_parse(dsm, net, storage=None, system=None):
    """JSON-Antworten → Gerätedaten. Getrennt vom Abruf, damit es testbar bleibt."""
    system, storage = system or {}, storage or {}
    out = {"name": net.get("hostname") or "", "model": dsm.get("model") or system.get("model") or "", "serial": dsm.get("serial") or "",
           "fw": dsm.get("version_string") or system.get("firmware_ver") or "", "nics": [], "hw": [], "pools": [], "bad_disks": 0}
    for n, i in enumerate(net.get("interfaces") or [], 1):
        ips = i.get("ip") or []
        ip = (ips[0].get("address") if ips and isinstance(ips[0], dict) else ips[0] if ips and isinstance(ips, list) else ips if isinstance(ips, str) else "") or ""
        if i.get("type") in ("lo", "tunnel", "ovs") or (i.get("id") or "").startswith(("lo", "docker", "sit", "tun")):
            continue
        iid = i.get("id") or ""
        m = re.match(r"^(?:ovs_)?(eth|bond)(\d+)$", iid)
        name = f"{'LAN' if m.group(1) == 'eth' else 'Bond'} {int(m.group(2)) + 1}" if m else (iid or f"LAN {n}")
        out["nics"].append({"idx": n, "name": name, "ip": ip if ip and not ip.startswith("169.254.") else "",
                            "mac": (i.get("mac") or "").lower().replace("-", ":"), "up": None, "speed": "1G"})
    cpu = " ".join(x for x in (system.get("cpu_vendor"), system.get("cpu_family"), system.get("cpu_series")) if x)
    if cpu:
        out["hw"].append({"icon": "glyph-cpu", "label": "CPU", "value": cpu, "sub": f"{system.get('cpu_cores')} Kerne" if system.get("cpu_cores") else ""})
    ram = dsm.get("ram") or system.get("ram_size")
    if ram:
        out["hw"].append({"icon": "glyph-ram", "label": "MEMORY", "value": f"{round(int(ram) / 1024) or 1} GB" if int(ram) >= 1024 else f"{ram} MB",
                          "sub": f"System {dsm.get('temperature')} °C" if dsm.get("temperature") else ""})
    for d in storage.get("disks") or []:
        state, smart = d.get("status") or "", d.get("smart_status") or ""
        ok = state in ("normal", "") and smart in ("normal", "safe", "")
        out["bad_disks"] += 0 if ok else 1
        ssd = d.get("isSsd") or d.get("diskType") in ("SSD", "M.2 NVMe", "NVMe")
        try:
            size = _size(d.get("size_total"))
        except (TypeError, ValueError):
            size = ""
        out["hw"].append({"icon": "glyph-ssd" if ssd else "glyph-hdd", "label": (d.get("name") or d.get("id") or "Platte").upper().replace("DRIVE", "SCHACHT").replace("LAUFWERK", "SCHACHT"),
                          "value": f"{(d.get('vendor') or '').strip()} {(d.get('model') or '').strip()} {size}".strip(),
                          "sub": " · ".join(x for x in ("Zustand " + (state if ok else f"{state}/{smart}") if state else "", f"{d['temp']} °C" if d.get("temp") else "", d.get("serial") or "") if x)})
    for v in storage.get("volumes") or []:
        try:
            total, used = float(v["size"]["total"]), float(v["size"]["used"])
        except (KeyError, TypeError, ValueError):
            continue
        if total <= 0:
            continue
        num = re.sub(r"\D", "", v.get("id") or "")
        layout = " · ".join(x for x in (RAID.get(v.get("device_type"), v.get("device_type") or ""), v.get("fs_type") or "",
                                        "" if v.get("status") in ("normal", None) else "⚠ " + v["status"]) if x)
        out["pools"].append({"name": v.get("display_name") or (f"Volume {num}" if num else v.get("id") or "Volume"), "layout": layout,
                             "pct": round(used / total * 100), "used": f"{_size(used)} von {_size(total)} belegt"})
        out["bad_disks"] += 0 if v.get("status") in ("normal", None) else 1
    return out


def synology_update_parse(r, fw):
    """SYNO.Core.Upgrade.Server/check → Update-Eintrag. Die Felder sind nicht offiziell dokumentiert und je nach DSM
    verschieden verschachtelt (available/version, update.available/update.version); fehlt beides, gibt es keinen Eintrag."""
    if not isinstance(r, dict):
        return None
    u = r.get("update") if isinstance(r.get("update"), dict) else r
    avail = u.get("available")
    if avail is None:
        return None
    vd = u.get("version_details") if isinstance(u.get("version_details"), dict) else {}
    ver = u.get("version") or vd.get("os_version")
    fw = re.sub(r"^DSM\s*", "", fw or "")
    return {"key": "synology:dsm", "title": "DSM", "installed": fw, "latest": ver or fw, "available": bool(avail),
            "url": u.get("release_note") or None}


def sync_synology(integ):
    c = integ["config"]
    raw = (c.get("host") or "").strip()
    scheme, host, port = endpoint(c, 5001)
    if "://" not in raw and str(port) in ("5000", "80"):        # 5000 ist bei Synology der unverschlüsselte Standardport
        scheme = "http"
    if not c.get("user") or not c.get("password"):
        raise RuntimeError("Benutzer und Passwort fehlen")
    reach(host, port)
    base = f"{scheme}://{host}:{port}/webapi/"
    apis, sid = {}, ""

    def call(api, method, post=False, **params):
        a = apis.get(api) or {"path": "query.cgi" if api == "SYNO.API.Info" else "entry.cgi", "maxVersion": 1}
        q = {"api": api, "version": min(int(a.get("maxVersion") or 1), params.pop("maxv", 99)), "method": method, **params}
        if sid:
            q["_sid"] = sid
        enc = urllib.parse.urlencode(q)
        req = urllib.request.Request(base + a["path"] + ("" if post else "?" + enc), data=enc.encode() if post else None)
        try:
            with _OPENER.open(req, timeout=25) as r:
                return json.loads(r.read().decode())
        except json.JSONDecodeError:
            raise RuntimeError("Synology: unerwartete Antwort – ist das die DSM-Oberfläche (Port prüfen)?") from None
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(explain(e, "Synology")) from None

    def data(api, method, **params):
        r = call(api, method, **params)
        if not r.get("success"):
            raise RuntimeError(f"Synology: {api} abgelehnt (Fehler {(r.get('error') or {}).get('code')})")
        return r.get("data") or {}

    apis.update(data("SYNO.API.Info", "query", query="SYNO.API.Auth,SYNO.DSM.Info,SYNO.DSM.Network,SYNO.Storage.CGI.Storage,SYNO.Core.System"))
    if "SYNO.API.Auth" not in apis:
        raise RuntimeError("Synology: Anmelde-Schnittstelle nicht gefunden – ist das ein Synology-NAS?")
    login = call("SYNO.API.Auth", "login", post=True, maxv=6, account=c["user"].strip(), passwd=c["password"], session="HomeAtlas", format="sid")
    if not login.get("success"):
        code = (login.get("error") or {}).get("code")
        raise RuntimeError("Synology: Anmeldung abgelehnt – " + SYNO_ERR.get(code, f"Fehler {code}"))
    sid = login["data"]["sid"]
    try:
        try:
            dsm, net = data("SYNO.DSM.Info", "getinfo"), data("SYNO.DSM.Network", "list")
        except RuntimeError as e:
            if "Fehler 105" in str(e) or "Fehler 119" in str(e):
                raise RuntimeError("Synology: angemeldet, aber ohne Zugriff auf die Systeminformationen – der Benutzer muss zur Administratorgruppe gehören") from None
            raise
        extra = []
        for api, method, kw in (("SYNO.Storage.CGI.Storage", "load_info", {}), ("SYNO.Core.System", "info", {})):
            try:
                extra.append(data(api, method, **kw))
            except RuntimeError:
                extra.append(None)
        info = synology_parse(dsm, net, *extra)
        try:                                          # DSM-Update: Stand der eigenen Prüfung des NAS
            upg = data("SYNO.Core.Upgrade.Server", "check")
        except RuntimeError:
            upg = None
    finally:
        try:
            call("SYNO.API.Auth", "logout", maxv=6, session="HomeAtlas")
        except RuntimeError:
            pass
    dev, nics = apply_host(integ, info, host, kind="synology", vendor="Synology", icon="synology", dtype="nas",
                           os_name=info["fw"] if info["fw"].startswith("DSM") else f"DSM {info['fw']}".strip(), url=f"{scheme}://{host}:{port}")
    disks = sum(1 for h in info["hw"] if h["icon"] in ("glyph-hdd", "glyph-ssd"))
    warn = f" · ⚠ {info['bad_disks']} Warnung(en) bei Platten/Volumes" if info["bad_disks"] else ""
    miss = "" if extra[0] is not None else " · Speicher nicht lesbar (Administratorrechte nötig)"
    item = synology_update_parse(upg, info["fw"])
    if item:
        from .. import updates
        updates.record(dev["id"], "synology", [item])
        miss += f" · DSM-Update {item['latest']} verfügbar" if item["available"] else ""
    return f"{info['name'] or host} · {info['model']} · {len(nics)} Netzwerkkarten, {disks} Platten, {len(info['pools'])} Volumes{warn}{miss}"

# Alles aus diesem Modul steht den anderen Teilen der Anbindungen per "from .x import *" zur Verfügung, auch die Helfer mit Unterstrich.
__all__ = [n for n in dir() if not n.startswith("__")]
