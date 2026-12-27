"""Geräteliste: alle Geräte mit ihrem Zustand in einer Zeile, dazu Tags, eigene Bereiche und Sammelaktionen.

Der Zustand kommt aus drei Quellen, die sonst auf drei Seiten liegen: Checks (Überwachung), Meldungen der Melder und
Anbindungen (Patchstand) und die Ports eines Switches. Tags sind freie Wörter in meta.tags, ein eigener Bereich steht in
meta.area_own und ersetzt für dieses Gerät den Bereich, der sich sonst aus dem Typ ergibt.
"""
from fastapi import APIRouter, Body, HTTPException

from . import alarm, audit, db, reports, types

router = APIRouter()
TAG_MAX, TAGS_PER_DEV = 30, 20


def clean_tags(tags):
    """Liste oder Komma-Text → saubere, eindeutige Tags (Groß-/Kleinschreibung bleibt, verglichen wird ohne)."""
    if isinstance(tags, str):
        tags = tags.replace(";", ",").split(",")
    out, seen = [], set()
    for t in tags or []:
        t = " ".join(str(t).replace("#", " ").split())[:TAG_MAX]
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return sorted(out, key=str.lower)[:TAGS_PER_DEV]


def guest_ids():
    return {r["id"] for r in db.q("SELECT id FROM devices WHERE guest=1")}


def set_guest(ids, on):
    """Geräte als Gast kennzeichnen oder zurückholen. Ein Gast wird nicht überwacht: seine Checks werden abgeschaltet und
    beim Zurückholen wieder eingeschaltet (nur die, die vorher an waren)."""
    n = 0
    for dev in db.q(f"SELECT * FROM devices WHERE id IN ({','.join('?' * len(ids))})", list(ids)) if ids else []:
        meta = dict(dev.get("meta") or {})
        if on and not dev.get("guest"):
            was = [c["id"] for c in db.q("SELECT id FROM checks WHERE device_id=? AND enabled=1", (dev["id"],))]
            db.x("UPDATE checks SET enabled=0 WHERE device_id=?", (dev["id"],))
            meta.update(guest_since=db.now(), guest_checks=was)
            for k in ("maint_until", "report_told", "port_told"):
                meta.pop(k, None)
            db.update("devices", dev["id"], {"guest": 1, "meta": meta})
            n += 1
        elif not on and dev.get("guest"):
            for cid in meta.pop("guest_checks", None) or []:
                db.x("UPDATE checks SET enabled=1 WHERE id=? AND device_id=?", (cid, dev["id"]))
            meta.pop("guest_since", None)
            db.update("devices", dev["id"], {"guest": 0, "meta": meta})
            n += 1
    return n


@router.get("/api/guests")
def guests():
    """Die ausgeblendeten Geräte, zuletzt gesehene zuerst."""
    rows = db.q("SELECT id, name, type, ip, mac, vendor, hostname, room, status, last_seen, source, meta FROM devices WHERE guest=1 ORDER BY last_seen IS NULL, last_seen DESC")
    return {"guests": [{**{k: r[k] for k in ("id", "name", "type", "ip", "mac", "vendor", "hostname", "room", "status", "last_seen", "source")},
                        "since": (r.get("meta") or {}).get("guest_since"), "ssid": ((r.get("meta") or {}).get("unifi_client") or {}).get("ssid")} for r in rows]}


def overview():
    """Je Gerät: Stufe, ausgefallene Checks, Probleme, Updates, Neustart, Wartung, laufender Auftrag."""
    now = db.now()
    patch = {r["id"]: r for r in reports.patchstate()["rows"]}
    checks = {}
    from . import monitor
    for c in db.q("SELECT device_id, status, name, ack_at, ack_until FROM checks WHERE enabled=1 AND device_id IS NOT NULL"):
        e = checks.setdefault(c["device_id"], {"total": 0, "down": []})
        e["total"] += 1
        if c["status"] == "down" and not monitor.is_acked(c, now):
            e["down"].append(c["name"])
    devs = db.q("SELECT id, parent_id, type, status, meta, guest FROM devices WHERE coalesce(guest,0)=0")
    by_id = {d["id"]: d for d in devs}
    rows, tags, areas = [], {}, {}
    for d in devs:
        meta = d.get("meta") or {}
        p, c = patch.get(d["id"]), checks.get(d["id"]) or {"total": 0, "down": []}
        probs = [x for x in (p["problems"] if p else []) if not x.get("ack")]
        rep = (p or {}).get("report") or {}
        level = "bad" if c["down"] or any(x["level"] == "bad" for x in probs) else "warn" if probs else "ok"
        unreachable = d.get("status") == "offline" and not c["total"] and not rep
        if level == "ok" and unreachable:
            level = "warn"                                   # ohne Check und Melder, aber vom Scan als nicht erreichbar gesehen
        rows.append({"id": d["id"], "level": level, "checks": c["total"], "down": c["down"][:6],
                     "problems": [{"key": x["key"], "level": x["level"], "text": x["text"]} for x in probs][:8], "unreachable": unreachable,
                     "updates": rep.get("updates") if rep else ((p or {}).get("firmware") or None), "security": rep.get("security") or 0,
                     "reboot": bool(rep.get("reboot")), "patch": bool(p), "received": rep.get("received"),
                     "maint": alarm.in_maintenance(d, now, by_id) or None,
                     "job": (p or {}).get("job", {}).get("status") if (p or {}).get("job") and p["job"]["status"] in ("pending", "sent") else None})
        for t in meta.get("tags") or []:
            tags[t] = tags.get(t, 0) + 1
        if meta.get("area_own"):
            areas[meta["area_own"]] = areas.get(meta["area_own"], 0) + 1
    return {"now": now, "rows": rows, "tags": [{"name": k, "count": v} for k, v in sorted(tags.items(), key=lambda kv: kv[0].lower())],
            "areas_own": sorted(areas, key=str.lower)}


@router.get("/api/devlist")
def get_overview():
    return overview()


@router.post("/api/devlist/bulk")
def bulk(d: dict = Body(...)):
    """Mehrere Geräte auf einmal ändern. {ids: […], type?, room?, area_own?, tags_add?, tags_remove?, tags?, maint_hours?, delete?}
    Leerer Text bei room oder area_own entfernt die Angabe. tags ersetzt die Liste, tags_add und tags_remove ändern sie."""
    ids = [i for i in {reports._int(x, 1) for x in (d.get("ids") or [])} if i]
    if not ids:
        raise HTTPException(400, "Keine Geräte gewählt")
    if len(ids) > 2000:
        raise HTTPException(400, "Zu viele Geräte auf einmal")
    if "type" in d and not types.get(d["type"]):
        raise HTTPException(400, "Diesen Gerätetyp gibt es nicht")
    if "guest" in d and len(d) > 2:
        raise HTTPException(400, "Gast setzen lässt sich nicht mit anderen Änderungen verbinden")
    if d.get("guest"):
        hosts = db.q(f"SELECT DISTINCT p.name FROM devices p JOIN devices c ON c.parent_id=p.id WHERE p.id IN ({','.join('?' * len(ids))}) AND coalesce(c.guest,0)=0", ids)
        if hosts:
            raise HTTPException(400, "Auf diesen Geräten läuft oder hängt noch etwas, sie können kein Gast sein: " + ", ".join(h["name"] for h in hosts[:5]))
    if "guest" in d:
        names = [x["name"] for x in db.q(f"SELECT name FROM devices WHERE id IN ({','.join('?' * len(ids))})", ids)]
        with audit.track("Geräte", f"{len(names)} Geräte: {'als Gast ausblenden' if d['guest'] else 'aus den Gästen zurückholen'}", {"geräte": names[:40]}):
            return {"ok": True, "changed": set_guest(ids, bool(d["guest"]))}
    if d.get("delete") and len(d) > 2:
        raise HTTPException(400, "Löschen lässt sich nicht mit anderen Änderungen verbinden")
    add, rem = clean_tags(d.get("tags_add")), {t.lower() for t in clean_tags(d.get("tags_remove"))}
    hours = None
    if d.get("maint_hours") is not None:
        try:
            hours = float(d["maint_hours"])
        except (TypeError, ValueError):
            raise HTTPException(400, "maint_hours muss eine Zahl sein") from None
        if hours < 0 or hours > alarm.MAX_H:
            raise HTTPException(400, f"maint_hours: 0 bis {alarm.MAX_H}")
    devs = db.q(f"SELECT * FROM devices WHERE id IN ({','.join('?' * len(ids))})", ids)
    what = "löschen" if d.get("delete") else ", ".join(k for k in ("type", "room", "area_own", "tags", "tags_add", "tags_remove", "maint_hours") if k in d)
    with audit.track("Geräte", f"{len(devs)} Geräte: {what}", {"geräte": [x["name"] for x in devs][:40], **{k: v for k, v in d.items() if k != "ids"}}):
        for dev in devs:
            if d.get("delete"):
                db.delete_device(dev["id"])
                continue
            patch, meta = {}, dict(dev.get("meta") or {})
            if "type" in d:
                patch["type"] = d["type"]
            if "room" in d:
                patch["room"] = str(d["room"] or "").strip()[:80] or None
            if "area_own" in d:
                a = " ".join(str(d["area_own"] or "").split())[:40]
                if a:
                    meta["area_own"] = a
                else:
                    meta.pop("area_own", None)
            if "tags" in d or add or rem:
                cur = clean_tags(d["tags"]) if "tags" in d else list(meta.get("tags") or [])
                cur = clean_tags([t for t in cur if t.lower() not in rem] + add)
                if cur:
                    meta["tags"] = cur
                else:
                    meta.pop("tags", None)
            if hours is not None:
                if hours:
                    meta["maint_until"] = db.now() + hours * 3600
                else:
                    meta.pop("maint_until", None)
            patch["meta"] = meta
            db.update("devices", dev["id"], patch)
    return {"ok": True, "changed": len(devs)}
