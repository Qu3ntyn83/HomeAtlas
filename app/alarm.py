"""Alarmlogik: Wartungszeit, Quittieren und Bestätigung vor dem Alarm.

Wartung   Ein Gerät (oder eines, auf dem es läuft) ist bis zu einem Zeitpunkt in Wartung: in dieser Zeit geht für das
          Gerät keine Nachricht raus. Der Zustand wird weiter erfasst. Besteht ein Problem nach der Wartung noch,
          kommt die Nachricht dann.
Quittiert Ein Problem aus dem Patchstand ist zur Kenntnis genommen: es zählt nicht mehr als Handlungsbedarf, bis es
          verschwindet. Kommt es später wieder, gilt es als neu.
Bestätigt Bei Meldern im Minutentakt muss ein Problem in mehreren Meldungen hintereinander stehen, bevor es rausgeht,
          und mehrfach fehlen, bevor es als behoben gilt. So meldet eine Platte, die um die Schwelle pendelt, nur einmal.
"""
from fastapi import APIRouter, Body, HTTPException

from . import db

router = APIRouter()
CONFIRM, CLEAR = 2, 3                 # Meldungen in Folge bis zum Alarm / bis ein Problem als behoben gilt
FAST_MIN = 30                         # nur Melder mit höchstens diesem Abstand bestätigen; tägliche melden sofort
URGENT = ("smart:", "pool:", "stale")  # das wartet nicht auf eine zweite Meldung
MAX_H = 24 * 14


def in_maintenance(dev, now=None, devs=None):
    """Zeitpunkt, bis zu dem das Gerät in Wartung ist (auch geerbt vom Wirt), sonst 0."""
    now = now or db.now()
    if dev and dev.get("guest") is None and dev.get("id"):   # die Abfrage des Aufrufers hat die Spalte nicht geholt
        dev = {**dev, "guest": (db.one("SELECT guest FROM devices WHERE id=?", (dev["id"],)) or {}).get("guest") or 0}
    if dev and dev.get("guest"):
        return now + 10 * 365 * 86400                        # Gäste melden nie
    seen = set()
    while dev and dev["id"] not in seen:
        seen.add(dev["id"])
        until = ((dev.get("meta") or {}).get("maint_until")) or 0
        if until > now:
            return until
        pid = dev.get("parent_id")
        dev = (devs.get(pid) if devs is not None else db.one("SELECT id, parent_id, meta FROM devices WHERE id=?", (pid,))) if pid else None
    return 0


def confirm(meta, present, fast):
    """Zählt mit, wie oft ein Problem in Folge gemeldet wurde (seen) oder fehlte (gone). Gibt die bestätigten Schlüssel zurück."""
    seen, gone = dict(meta.get("report_seen") or {}), dict(meta.get("report_gone") or {})
    told = set(meta.get("report_told") or [])
    for k in present:
        seen[k] = min(99, seen.get(k, 0) + 1)
        gone.pop(k, None)
    for k in list(seen):
        if k not in present:
            del seen[k]
    for k in told - set(present):
        gone[k] = gone.get(k, 0) + 1
    for k in list(gone):
        if k not in told or k in present:
            del gone[k]
    meta["report_seen"], meta["report_gone"] = seen, gone
    need = CONFIRM if fast else 1
    return {k for k in present if seen[k] >= need or k.startswith(URGENT)}


def still_told(meta, present, fast):
    """Schon gemeldete Probleme, die gerade fehlen, aber noch nicht oft genug, um als behoben zu gelten."""
    if not fast:
        return set()
    gone = meta.get("report_gone") or {}
    return {k for k in meta.get("report_told") or [] if k not in present and gone.get(k, 0) < CLEAR}


def acked(meta):
    return set((meta.get("report_ack") or {}).keys())


def prune_ack(meta, present):
    """Quittungen für Probleme, die es nicht mehr gibt, verfallen."""
    ack = {k: v for k, v in (meta.get("report_ack") or {}).items() if k in present}
    if ack:
        meta["report_ack"] = ack
    else:
        meta.pop("report_ack", None)
    return meta


def tick():
    """Abgelaufene Wartung beenden und sagen, was danach noch ausgefallen ist."""
    from . import monitor
    now = db.now()
    for dev in db.q("SELECT * FROM devices WHERE meta LIKE ?", ('%"maint_until"%',)):
        meta = dict(dev.get("meta") or {})
        if (meta.get("maint_until") or 0) > now:
            continue
        meta.pop("maint_until", None)
        db.update("devices", dev["id"], {"meta": meta})
        ids = [dev["id"]] + [d["id"] for d in db.q("SELECT id FROM devices WHERE parent_id=?", (dev["id"],))]
        down = db.q(f"SELECT name FROM checks WHERE enabled=1 AND status='down' AND device_id IN ({','.join('?' * len(ids))})", ids)
        if down:
            monitor.queue(f"🔴 {dev['name']}: Wartung beendet, weiterhin ausgefallen: " + ", ".join(c["name"] for c in down[:5])
                          + (" …" if len(down) > 5 else ""), monitor.area_of(dev), "down")


@router.post("/api/devices/{device_id}/maintenance")
def set_maintenance(device_id: int, d: dict = Body(...)):
    """{hours: 4} setzt das Gerät so lange in Wartung, {hours: 0} beendet sie."""
    dev = db.one("SELECT * FROM devices WHERE id=?", (device_id,))
    if not dev:
        raise HTTPException(404, "Gerät nicht gefunden")
    try:
        hours = float(d.get("hours") or 0)
    except (TypeError, ValueError):
        raise HTTPException(400, "hours muss eine Zahl sein") from None
    if hours < 0 or hours > MAX_H:
        raise HTTPException(400, f"hours: 0 bis {MAX_H}")
    meta = dict(dev.get("meta") or {})
    if hours:
        meta["maint_until"] = db.now() + hours * 3600
    else:
        meta.pop("maint_until", None)
    db.update("devices", device_id, {"meta": meta})
    return {"ok": True, "until": meta.get("maint_until")}


@router.post("/api/devices/{device_id}/ack")
def set_ack(device_id: int, d: dict = Body(...)):
    """{key: "disk:/", on: true} quittiert ein Problem aus dem Patchstand, on: false nimmt die Quittung zurück."""
    dev = db.one("SELECT * FROM devices WHERE id=?", (device_id,))
    key = str(d.get("key") or "")[:120]
    if not dev or not key:
        raise HTTPException(404, "Gerät oder Problem nicht gefunden")
    meta = dict(dev.get("meta") or {})
    ack = dict(meta.get("report_ack") or {})
    if d.get("on", True):
        ack[key] = db.now()
    else:
        ack.pop(key, None)
    meta["report_ack"] = ack
    if not ack:
        meta.pop("report_ack")
    db.update("devices", device_id, {"meta": meta})
    return {"ok": True, "acked": sorted(ack)}
