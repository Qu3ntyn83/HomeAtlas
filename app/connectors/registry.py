"""Anbindungen: Verzeichnis der Anbindungen und der Abgleich selbst."""
import urllib.parse


from .. import db, vault  # noqa: F401
from .base import *  # noqa: F401,F403
from .proxmox import *  # noqa: F401,F403
from .docker import *  # noqa: F401,F403
from .snmp import *  # noqa: F401,F403
from .opnsense import *  # noqa: F401,F403
from .common import *  # noqa: F401,F403
from .qnap import *  # noqa: F401,F403
from .synology import *  # noqa: F401,F403
from .ipmi import *  # noqa: F401,F403
from .homeassistant import *  # noqa: F401,F403
from .unifi import *  # noqa: F401,F403


from typing import Protocol

class Connector(Protocol):
    """Existing connector contract: receive integration record, return status summary."""
    def __call__(self, integ: dict) -> str: ...


SYNC: dict[str, Connector] = {"proxmox": sync_proxmox, "docker": sync_docker, "snmp": sync_snmp, "opnsense": sync_opnsense, "qnap": sync_qnap, "synology": sync_synology, "ipmi": sync_ipmi,
        "homeassistant": sync_homeassistant, "unifi": sync_unifi}


def config_host(cfg):
    """Adresse aus den Einstellungen einer Anbindung, ohne Protokoll und Port ('' wenn keine drinsteht)."""
    raw = str((cfg or {}).get("host") or (cfg or {}).get("url") or "").strip()
    if not raw or raw.lower() in ("local", "lokal") or raw.startswith("unix://"):
        return ""
    return (urllib.parse.urlparse(raw if "://" in raw else "//" + raw).hostname or "").lower()


def link_device(integ_id):
    """Hat eine Anbindung noch kein Gerät, das zur eingetragenen Adresse passende zuordnen. So steht in der Oberfläche,
    wozu sie gehört, und derselbe Dienst wird nicht noch einmal als Vorschlag angeboten."""
    integ = db.one("SELECT * FROM integrations WHERE id=?", (integ_id,))
    host = config_host((integ or {}).get("config"))
    if not integ or integ.get("device_id") or not host:
        return None
    d = db.one("SELECT id FROM devices WHERE ip=? OR lower(hostname)=? OR lower(name)=? ORDER BY parent_id IS NOT NULL, id LIMIT 1", (host, host, host))
    if not d:
        for x in db.q("SELECT id, meta FROM devices WHERE meta LIKE ?", (f'%"{host}"%',)):
            if any(isinstance(a, dict) and a.get("ip") == host for a in (x.get("meta") or {}).get("addrs") or []):
                d = x
                break
    if d:
        db.x("UPDATE integrations SET device_id=? WHERE id=?", (d["id"], integ_id))
    return d["id"] if d else None


def sync(integ_id):
    integ = db.one("SELECT * FROM integrations WHERE id=?", (integ_id,))
    if not integ:
        return "nicht gefunden"
    try:
        handler = SYNC.get(integ["kind"])
        if handler is None:
            raise ValueError("Unbekannte Anbindung")
        if vault.locked(integ.get("config")):
            raise ValueError(vault.LOCKED_MSG)
        status = "ok · " + handler(integ)
        link_device(integ_id)
    except Exception as e:  # noqa: BLE001 – Status wird in der Oberfläche angezeigt
        status = "Fehler: " + explain(e, KINDS.get(integ["kind"], {}).get("label", "Anbindung"))[:300]
    db.x("UPDATE integrations SET last_sync=?, last_status=? WHERE id=?", (db.now(), status, integ_id))
    return status


def due_syncs():
    interval = max(1, int(db.setting("sync_interval_min") or 15)) * 60
    for i in db.q("SELECT id, last_sync FROM integrations WHERE enabled=1"):
        if db.now() - (i.get("last_sync") or 0) >= interval:
            sync(i["id"])

# Alles aus diesem Modul steht den anderen Teilen der Anbindungen per "from .x import *" zur Verfügung, auch die Helfer mit Unterstrich.
__all__ = [n for n in dir() if not n.startswith("__")]
