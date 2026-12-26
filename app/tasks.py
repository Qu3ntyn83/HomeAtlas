"""Aufgaben und Lage: was ist zu tun, und wie steht es um die einzelnen Bereiche?

Aufgaben sind eigene Einträge (einmalig oder wiederkehrend, optional an einem Gerät). Dazu kommen
abgeleitete Aufgaben, die HomeAtlas aus dem Zustand liest (Sicherheitsupdates, volle Platte, Firmware,
ablaufendes Zertifikat). Sie werden nicht gespeichert und verschwinden, sobald die Ursache behoben ist.
"""
from fastapi import APIRouter, Body, HTTPException, Request

from . import db, monitor, reports, services, sources, types, updates

router = APIRouter()
DAY = 86400


def _area(dev):
    return monitor.area_of(dev) if dev else "other"


def derived(now=None):
    """Aufgaben, die sich aus dem Zustand ergeben."""
    now = now or db.now()
    out = []
    for d in db.q("SELECT id, name, type, meta FROM devices WHERE coalesce(guest,0)=0"):
        meta = d.get("meta") or {}
        for key, lvl, text in reports.problems(meta.get("report"), now, reports.thresholds(meta)):
            if key in (meta.get("report_ack") or {}):       # quittiert: keine Aufgabe mehr
                continue
            what = {"security": "Sicherheitsupdates einspielen", "updates": "Updates einspielen", "reboot": "Neustart einplanen",
                    "units": "Fehlgeschlagene Dienste prüfen", "stale": "Melder prüfen", "skew": "Uhrzeit prüfen",
                    "update_error": "Paketverwaltung prüfen"}.get(key, "Platz schaffen" if key.startswith("disk:") else "Prüfen")
            out.append({"key": f"rep:{d['id']}:{key}", "title": f"{what}: {d['name']}", "detail": text, "level": lvl,
                        "device_id": d["id"], "area": _area(d), "view": "patch"})
        for key, lvl, text in [tuple(p) for p in meta.get("port_problems") or []]:
            if key in (meta.get("report_ack") or {}):
                continue
            out.append({"key": f"port:{d['id']}:{key}", "title": f"Netzwerk-Port prüfen: {d['name']}", "detail": text, "level": lvl,
                        "device_id": d["id"], "area": _area(d), "view": "patch"})
        for key, lvl, text in sources.eol_problems(meta):
            out.append({"key": f"eol:{d['id']}", "title": f"Betriebssystem ablösen: {d['name']}", "detail": text, "level": lvl,
                        "device_id": d["id"], "area": _area(d), "view": "patch"})
        for u in updates.pending(d):
            ver = f"{u.get('installed') or '?'} → {u['latest']}" if u.get("latest") else ""
            out.append({"key": f"fw:{d['id']}:{u['key']}", "title": f"{u.get('title') or 'Update'} einspielen: {d['name']}", "detail": ver,
                        "level": "warn", "device_id": d["id"], "area": _area(d), "view": "patch"})
    try:
        for s in services.overview()["services"]:
            if s.get("cert_days") is not None and s["cert_days"] < services.CERT_WARN_DAYS:
                out.append({"key": f"cert:{s['host']}", "title": f"Zertifikat erneuern: {s['name']}",
                            "detail": "abgelaufen" if s["cert_days"] < 0 else f"läuft in {s['cert_days']} Tagen ab", "level": "bad",
                            "device_id": s.get("device_id"), "area": "apps", "view": "services"})
    except Exception:  # noqa: BLE001 – ohne Dienste gibt es eben keine Zertifikatsaufgaben
        pass
    try:
        from . import protect
        for b in protect.derived(now):
            d = next((x for x in [db.one("SELECT id, name, type FROM devices WHERE id=?", (b["device_id"],))] if x), None) if b["device_id"] else None
            out.append({**b, "area": _area(d) if d else "storage"})
    except Exception:  # noqa: BLE001 – ohne Backup-Anbindung gibt es dazu keine Aufgaben
        pass
    out.sort(key=lambda t: (t["level"] != "bad", t["title"].lower()))
    return out


def _row(t, devs, now):
    d = devs.get(t.get("device_id"))
    state = "done" if t.get("done_at") else "overdue" if t.get("due") and t["due"] < now else \
        "soon" if t.get("due") and t["due"] < now + 7 * DAY else "open"
    return {**t, "device": d["name"] if d else None, "area": t.get("area") or _area(d), "state": state}


def listing(now=None):
    now = now or db.now()
    devs = {d["id"]: d for d in db.q("SELECT id, name, type FROM devices")}
    rows = [_row(t, devs, now) for t in db.q("SELECT * FROM tasks ORDER BY done_at IS NOT NULL, due IS NULL, due, id")]
    return {"tasks": [t for t in rows if t["state"] != "done"], "done": [t for t in rows if t["state"] == "done"][-30:][::-1],
            "derived": derived(now), "now": now, "areas": types.AREAS}


def lage(now=None):
    """Je Bereich: Geräte, was nicht erreichbar ist, fehlgeschlagene Checks, Handlungsbedarf, fällige Aufgaben."""
    now = now or db.now()
    devs = db.q("SELECT id, name, type, status, meta FROM devices WHERE coalesce(guest,0)=0")
    by_id = {d["id"]: d for d in devs}
    out = {k: {"key": k, "label": v, "devices": 0, "offline": [], "checks": [], "todo": [], "tasks": []} for k, v in types.AREAS.items()}
    for d in devs:
        if types.base(d["type"]) in ("group", "patchpanel", "shelf", "blank", "cablemgmt"):
            continue
        a = out[_area(d)]
        a["devices"] += 1
        if d["status"] == "offline":
            a["offline"].append({"id": d["id"], "name": d["name"]})
    for c in monitor.light():
        if c.get("enabled") and c.get("status") == "down":
            d = by_id.get(c.get("device_id"))
            out[monitor.area_of(d, c.get("kind")) if d else "other"]["checks"].append({"id": c["id"], "name": c["name"], "device_id": c.get("device_id")})
    for t in derived(now):
        out[t["area"] if t["area"] in out else "other"]["todo"].append({k: t[k] for k in ("title", "detail", "level", "device_id", "view")})
    for t in listing(now)["tasks"]:
        if t["state"] in ("overdue", "soon"):
            out[t["area"] if t["area"] in out else "other"]["tasks"].append({"id": t["id"], "title": t["title"], "state": t["state"], "due": t["due"]})
    for a in out.values():
        bad = a["offline"] or a["checks"] or any(x["level"] == "bad" for x in a["todo"]) or any(x["state"] == "overdue" for x in a["tasks"])
        a["level"] = "bad" if bad else "warn" if a["todo"] or a["tasks"] else "ok" if a["devices"] else "empty"
    return {"areas": [a for a in out.values() if a["level"] != "empty"], "now": now}


def tick():
    """Überfällige Aufgaben einmal melden."""
    now = db.now()
    for t in db.q("SELECT * FROM tasks WHERE done_at IS NULL AND due IS NOT NULL AND due<? AND (told IS NULL OR told<>due)", (now,)):
        monitor.queue(f"🗓️ Aufgabe fällig: {t['title']}", t.get("area") or "other", "down")
        db.x("UPDATE tasks SET told=due WHERE id=?", (t["id"],))


def _clean(d, new=False):
    out = {}
    if "title" in d or new:
        out["title"] = (d.get("title") or "").strip()[:200]
        if not out["title"]:
            raise HTTPException(400, "Die Aufgabe braucht einen Titel")
    if "note" in d:
        out["note"] = (d.get("note") or "").strip()[:2000]
    if "area" in d:
        out["area"] = d["area"] if d.get("area") in types.AREAS else None
    for k, lo, hi in (("device_id", 1, 10 ** 9), ("every_days", 0, 3650)):
        if k in d:
            try:
                out[k] = max(lo, min(hi, int(d[k]))) if d[k] not in (None, "", 0, "0") else (0 if k == "every_days" else None)
            except (TypeError, ValueError):
                raise HTTPException(400, f"Ungültiger Wert für {k}") from None
    if "due" in d:
        v = d.get("due")
        if v in (None, ""):
            out["due"] = None
        else:
            try:
                if isinstance(v, str) and "-" in v:                   # Datum aus dem Formular: JJJJ-MM-TT, fällig am Ende des Tages
                    import datetime
                    out["due"] = datetime.datetime.strptime(v[:10], "%Y-%m-%d").timestamp() + DAY - 1
                else:
                    out["due"] = float(v)
            except (TypeError, ValueError):
                raise HTTPException(400, "Fälligkeit als Datum angeben") from None
    return out


@router.get("/api/tasks")
def get_tasks():
    return listing()


@router.get("/api/lage")
def get_lage():
    return lage()


@router.post("/api/tasks")
def add_task(request: Request, d: dict = Body(...)):
    row = {**_clean(d, True), "created": db.now(), "created_by": request.state.user["username"]}
    if row.get("every_days") and not row.get("due"):
        row["due"] = db.now() + row["every_days"] * DAY
    cols = list(row)
    return {"id": db.x(f"INSERT INTO tasks({','.join(cols)}) VALUES({','.join('?' * len(cols))})", [row[k] for k in cols])}


@router.put("/api/tasks/{tid}")
def change_task(tid: int, d: dict = Body(...)):
    if not db.one("SELECT id FROM tasks WHERE id=?", (tid,)):
        raise HTTPException(404, "Aufgabe nicht gefunden")
    row = _clean(d)
    if row:
        db.x(f"UPDATE tasks SET {','.join(k + '=?' for k in row)} WHERE id=?", [*row.values(), tid])
    return {"ok": True}


@router.post("/api/tasks/{tid}/done")
def done_task(tid: int, request: Request, d: dict = Body(default={})):
    """Erledigen. Wiederkehrende Aufgaben rücken um ihren Abstand weiter, einmalige sind abgeschlossen. {undo: true} öffnet wieder."""
    t = db.one("SELECT * FROM tasks WHERE id=?", (tid,))
    if not t:
        raise HTTPException(404, "Aufgabe nicht gefunden")
    now, who = db.now(), request.state.user["username"]
    if d.get("undo"):
        db.x("UPDATE tasks SET done_at=NULL WHERE id=?", (tid,))
    elif t.get("every_days"):
        db.x("UPDATE tasks SET last_done=?, last_by=?, due=?, told=NULL WHERE id=?", (now, who, now + t["every_days"] * DAY, tid))
    else:
        db.x("UPDATE tasks SET done_at=?, last_done=?, last_by=? WHERE id=?", (now, now, who, tid))
    return {"ok": True}


@router.delete("/api/tasks/{tid}")
def del_task(tid: int):
    db.x("DELETE FROM tasks WHERE id=?", (tid,))
    return {"ok": True}
