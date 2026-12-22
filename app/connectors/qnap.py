"""Anbindungen: QNAP."""
import base64
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


from .. import db, vault  # noqa: F401
from .base import *  # noqa: F401,F403
from .proxmox import *  # noqa: F401,F403
from .docker import *  # noqa: F401,F403
from .snmp import *  # noqa: F401,F403
from .opnsense import *  # noqa: F401,F403
from .common import *  # noqa: F401,F403


# ------------------------------------------------------------------ QNAP
# QTS hat keine API-Schlüssel: Anmeldung mit Benutzer und Passwort liefert eine Sitzungs-ID, die nach dem Abruf wieder
# abgemeldet wird. Die Antworten sind XML.


def _size(b):
    b = float(b or 0)
    for unit, f in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6)):
        if b >= f:
            return f"{b / f:.1f}".rstrip("0").rstrip(".") + " " + unit
    return "0 GB"


def qnap_parse(sysinfo, disks=None, volumes=None):
    """XML-Antworten → Gerätedaten. Getrennt vom Abruf, damit es testbar bleibt."""
    t = lambda node, path: ((node.findtext(path) or "").strip() if node is not None else "")
    root = sysinfo.find("func/ownContent/root")
    if root is None:
        raise RuntimeError("QNAP: Systeminformationen fehlen in der Antwort – gehört der Benutzer zur Administratorgruppe?")
    out = {"name": t(root, "server_name"), "model": t(sysinfo, "model/displayModelName") or t(sysinfo, "model/modelName"),
           "serial": t(root, "serial_number"), "fw": " ".join(x for x in (t(sysinfo, "firmware/version"), t(sysinfo, "firmware/build")) if x),
           "platform": t(sysinfo, "firmware/name") or "QTS", "nics": [], "hw": [], "pools": []}
    try:
        cnt = int(t(root, "nic_cnt") or 0)
    except ValueError:
        cnt = 0
    for i in range(1, cnt + 1):
        ip, mac = t(root, f"eth_ip{i}"), t(root, f"eth_mac{i}").lower()
        if not mac and not ip:
            continue
        out["nics"].append({"idx": i, "name": t(root, f"ifname{i}") or t(root, f"dname{i}") or f"LAN {i}",
                            "ip": ip if ip and ip != "0.0.0.0" else "", "mac": mac, "up": t(root, f"eth_status{i}") == "1",
                            "speed": speed_label(t(root, f"eth_max_speed{i}"))})
    if t(root, "cpu_model"):
        out["hw"].append({"icon": "glyph-cpu", "label": "CPU", "value": re.sub(r"\(R\)|\(TM\)|CPU ", "", t(root, "cpu_model")).strip(),
                          "sub": (t(root, "cpu_tempc") + " °C") if t(root, "cpu_tempc") else ""})
    try:
        mem, free = float(t(root, "total_memory")), float(t(root, "free_memory") or 0)
        out["hw"].append({"icon": "glyph-ram", "label": "MEMORY", "value": f"{round(mem / 1000)} GB", "sub": f"{round((mem - free) / 1024, 1)} GB belegt"})
    except ValueError:
        pass
    bad = 0
    for d in disks.findall("Disk_Info/entry") if disks is not None else []:
        if not t(d, "Model"):
            continue
        health = t(d, "Health")
        ok = health.upper() in ("OK", "GOOD", "")
        bad += 0 if ok else 1
        ssd = t(d, "hd_is_ssd") == "1"
        temp = t(d, "Temperature/oC")
        out["hw"].append({"icon": "glyph-ssd" if ssd else "glyph-hdd", "label": f"SCHACHT {t(d, 'HDNo')}", "value": f"{t(d, 'Model')} {t(d, 'Capacity')}".strip(),
                          "sub": " · ".join(x for x in ("SMART " + (health or "?"), temp + " °C" if temp else "", t(d, "Serial")) if x)})
    out["bad_disks"] = bad
    if volumes is not None:
        labels = {t(v, "volumeValue"): t(v, "volumeLabel") or "Volume " + t(v, "volumeValue") for v in volumes.findall("volumeList/volume")}
        for u in volumes.findall("volumeUseList/volumeUse"):
            try:
                total, free = float(t(u, "total_size")), float(t(u, "free_size") or 0)
            except ValueError:
                continue
            if total <= 0:
                continue
            shares = [t(f, "sharename") for f in u.findall("folder_element") if t(f, "sharename")]
            out["pools"].append({"name": labels.get(t(u, "volumeValue"), "Volume " + t(u, "volumeValue")),
                                 "layout": ", ".join(shares[:8]) + (" …" if len(shares) > 8 else ""),
                                 "pct": round((total - free) / total * 100), "used": f"{_size(total - free)} von {_size(total)} belegt"})
    return out


def qnap_firmware_parse(root):
    """Antwort von sysRequest.cgi?subfunc=firm_update → neue Version ('' = aktuell), None wenn die Antwort nichts dazu sagt."""
    node = root.find(".//newVersion") if root is not None else None
    if node is None:
        return None
    v = (node.text or "").strip()
    return "" if v.lower() in ("", "none", "null", "0") else v


def sync_qnap(integ):
    c = integ["config"]
    raw = (c.get("host") or "").strip()
    scheme, host, port = endpoint(c, 443)
    if "://" not in raw and str(port) in ("8080", "80"):        # 8080 ist bei QNAP der unverschlüsselte Standardport
        scheme = "http"
    if not c.get("user") or not c.get("password"):
        raise RuntimeError("Benutzer und Passwort fehlen")
    reach(host, port)
    base = f"{scheme}://{host}:{port}/cgi-bin/"

    def call(path, data=None):
        req = urllib.request.Request(base + path, data=urllib.parse.urlencode(data).encode() if data else None)
        try:
            with _OPENER.open(req, timeout=20) as r:
                body = r.read()
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(explain(e, "QNAP")) from None
        try:
            return ET.fromstring(body)
        except ET.ParseError:
            raise RuntimeError("QNAP: unerwartete Antwort – ist das die Weboberfläche des NAS (Port prüfen)?") from None

    login = call("authLogin.cgi", {"user": c["user"].strip(), "pwd": base64.b64encode(c["password"].encode()).decode()})
    sid = (login.findtext("authSid") or "").strip()
    if (login.findtext("authPassed") or "").strip() != "1" or not sid:
        if (login.findtext("need_2sv") or "").strip() == "1":
            raise RuntimeError("QNAP: Für diesen Benutzer ist die zweistufige Anmeldung aktiv – dafür einen eigenen Benutzer ohne 2FA anlegen")
        raise RuntimeError("QNAP: Anmeldung abgelehnt – Benutzer/Passwort prüfen (nach mehreren Fehlversuchen sperrt das NAS die Adresse)")
    try:
        q = urllib.parse.quote(sid)
        sysinfo = call(f"management/manaRequest.cgi?subfunc=sysinfo&hd=no&multicpu=1&sid={q}")
        if (sysinfo.findtext("authPassed") or "").strip() == "0":
            raise RuntimeError("QNAP: angemeldet, aber ohne Zugriff auf die Systeminformationen – der Benutzer muss zur Administratorgruppe gehören")
        extra = []
        for path in (f"disk/qsmart.cgi?func=all_hd_data&sid={q}", f"management/chartReq.cgi?chart_func=disk_usage&disk_select=all&include=all&sid={q}"):
            try:
                extra.append(call(path))
            except RuntimeError:
                extra.append(None)                   # ältere Firmware kennt nicht jeden Abruf
        info = qnap_parse(sysinfo, *extra)
        try:
            newfw = qnap_firmware_parse(call(f"sys/sysRequest.cgi?subfunc=firm_update&sid={q}"))
        except RuntimeError:
            newfw = None                             # Abruf nicht möglich: kein Urteil
    finally:
        try:
            call(f"authLogout.cgi?logout=1&sid={urllib.parse.quote(sid)}")
        except RuntimeError:
            pass

    dev, nics = apply_host(integ, info, host, kind="qnap", vendor="QNAP", icon="qnap", dtype="nas",
                           os_name=f"{info['platform']} {info['fw']}".strip(), url=f"{scheme}://{host}:{port}")
    if newfw is not None:
        from .. import updates
        updates.record(dev["id"], "qnap", [{"key": "qnap:firmware", "title": "Firmware", "installed": info["fw"], "latest": newfw or None,
                                      "available": bool(newfw)}])
    disks = sum(1 for h in info["hw"] if h["label"].startswith("SCHACHT"))
    warn = f" · ⚠ {info['bad_disks']} Platte(n) mit SMART-Warnung" if info["bad_disks"] else ""
    return f"{info['name'] or host} · {info['model']} · {len(nics)} Netzwerkkarten, {disks} Platten, {len(info['pools'])} Volumes{warn}"

# Alles aus diesem Modul steht den anderen Teilen der Anbindungen per "from .x import *" zur Verfügung, auch die Helfer mit Unterstrich.
__all__ = [n for n in dir() if not n.startswith("__")]
