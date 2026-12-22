"""Anbindungen: IPMI / Redfish."""
import base64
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
from .synology import *  # noqa: F401,F403


# ------------------------------------------------------------------ IPMI / Redfish
def redfish_parse(system, manager=None, nic=None, thermal=None, power=None):
    system, manager, nic, thermal, power = (x or {} for x in (system, manager, nic, thermal, power))
    health = (system.get("Status") or {}).get("HealthRollup") or (system.get("Status") or {}).get("Health") or ""
    ip = next((a.get("Address") for a in nic.get("IPv4Addresses") or [] if a.get("Address") and a["Address"] != "0.0.0.0"), "")
    board = " ".join(x for x in ((system.get("Manufacturer") or "").strip(), (system.get("Model") or "").strip()) if x)
    out = {"name": system.get("HostName") or "", "model": board, "serial": (system.get("SerialNumber") or "").strip(), "health": health,
           "power": system.get("PowerState") or "", "hw": [], "warn": [],
           "nics": [{"idx": 1, "name": "IPMI", "ip": ip, "mac": (nic.get("MACAddress") or "").lower().replace("-", ":"), "up": True}] if (ip or nic.get("MACAddress")) else []}
    out["hw"].append({"icon": "glyph-board", "label": "MAINBOARD", "value": board or "unbekannt",
                      "sub": " · ".join(x for x in ("BIOS " + system["BiosVersion"] if system.get("BiosVersion") else "",
                                                    "BMC " + manager["FirmwareVersion"] if manager.get("FirmwareVersion") else "",
                                                    "SN " + out["serial"] if out["serial"] else "") if x)})
    watts = next((p.get("PowerConsumedWatts") for p in power.get("PowerControl") or [] if p.get("PowerConsumedWatts")), None)
    temps = [(t.get("Name") or "", t.get("ReadingCelsius")) for t in thermal.get("Temperatures") or [] if isinstance(t.get("ReadingCelsius"), (int, float))]
    cpu_t = [v for n, v in temps if "cpu" in n.lower()]
    fans = [f for f in thermal.get("Fans") or [] if isinstance(f.get("Reading"), (int, float)) and f["Reading"] > 0]
    psus = [p for p in power.get("PowerSupplies") or [] if (p.get("Status") or {}).get("State") != "Absent"]
    for group, items in (("Temperatur", thermal.get("Temperatures") or []), ("Lüfter", thermal.get("Fans") or []), ("Netzteil", psus)):
        for x in items:
            st = x.get("Status") or {}
            if st.get("State") == "Enabled" and st.get("Health") not in ("OK", None, ""):
                out["warn"].append(f"{group} {x.get('Name') or ''}: {st['Health']}".strip())
    sensors = " · ".join(x for x in (f"CPU {max(cpu_t):.0f} °C" if cpu_t else f"max. {max(v for _, v in temps):.0f} °C" if temps else "",
                                     f"{len(fans)} Lüfter" if fans else "", f"{watts:.0f} W" if watts else "") if x)
    out["hw"].append({"icon": "glyph-shield", "label": "ZUSTAND", "value": {"OK": "In Ordnung", "Warning": "Warnung", "Critical": "Kritisch"}.get(health, health or "unbekannt")
                      + ({"On": "", "Off": " · ausgeschaltet"}.get(out["power"], "")), "sub": sensors})
    for n, p in enumerate(psus, 1):
        out["hw"].append({"icon": "glyph-psu", "label": f"NETZTEIL {n}", "value": (p.get("Model") or p.get("Name") or "Netzteil").strip(),
                          "sub": " · ".join(x for x in (f"{p['PowerCapacityWatts']:.0f} W" if isinstance(p.get("PowerCapacityWatts"), (int, float)) else "",
                                                        (p.get("Status") or {}).get("Health") or "") if x)})
    return out


def sync_ipmi(integ):
    c = integ["config"]
    scheme, host, port = endpoint(c, 443)
    if not c.get("user") or not c.get("password"):
        raise RuntimeError("Benutzer und Passwort fehlen")
    reach(host, port)
    base = f"{scheme}://{host}:{port}"
    hdr = {"Authorization": "Basic " + base64.b64encode(f"{c['user'].strip()}:{c['password']}".encode()).decode(), "Accept": "application/json"}

    def get(path):
        return _get(base + path, hdr, timeout=25)

    def first(coll):                                  # Sammlung → erster Eintrag
        if not coll:
            return None
        m = (get(coll["@odata.id"]).get("Members") or [])
        return get(m[0]["@odata.id"]) if m else None

    def soft(fn):
        try:
            return fn()
        except Exception:  # noqa: BLE001 – Sensoren und Netzteile sind Zugabe
            return None

    try:
        root = get("/redfish/v1/")
        system = first(root.get("Systems"))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise RuntimeError("IPMI: Anmeldung abgelehnt – Benutzer/Passwort prüfen (Groß-/Kleinschreibung zählt, Supermicro-Standard ist ADMIN)") from None
        if e.code == 404:
            raise RuntimeError("IPMI: Dieser BMC bietet kein Redfish an – die BMC-Firmware ist dafür zu alt, bitte aktualisieren") from None
        raise RuntimeError(explain(e, "IPMI")) from None
    except json.JSONDecodeError:
        raise RuntimeError("IPMI: unerwartete Antwort – ist das die Adresse des BMC?") from None
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(explain(e, "IPMI")) from None
    if not system:
        raise RuntimeError("IPMI: Der BMC meldet kein System")
    manager = soft(lambda: first(root.get("Managers")))
    nic = soft(lambda: first(manager.get("EthernetInterfaces"))) if manager else None
    chassis = soft(lambda: first(root.get("Chassis")))
    thermal = soft(lambda: get(chassis["Thermal"]["@odata.id"])) if chassis and chassis.get("Thermal") else None
    power = soft(lambda: get(chassis["Power"]["@odata.id"])) if chassis and chassis.get("Power") else None
    info = redfish_parse(system, manager, nic, thermal, power)
    if not info["nics"] and re.match(r"^[\d.]+$", host or ""):
        info["nics"] = [{"idx": 1, "name": "IPMI", "ip": host, "mac": "", "up": True}]
    vendor = (system.get("Manufacturer") or "").strip()
    # der BMC antwortet auch bei ausgeschaltetem Server: Status nur setzen, wenn er eindeutig ist und das Gerät sonst keinen hat
    dev, _ = apply_host(integ, info, host, kind="ipmi", vendor=vendor, icon="supermicro" if "supermicro" in vendor.lower() else "",
                        dtype="server", hw_key="hw_bmc", status="offline" if info["power"] == "Off" else "", extra_only=True, url="")
    warn = " · ⚠ " + "; ".join(info["warn"][:3]) if info["warn"] else ""
    return f"{dev['name']} · {info['model'] or 'BMC'} · Zustand {info['health'] or '?'}, {info['power'] or '?'}{warn}"

# Alles aus diesem Modul steht den anderen Teilen der Anbindungen per "from .x import *" zur Verfügung, auch die Helfer mit Unterstrich.
__all__ = [n for n in dir() if not n.startswith("__")]
