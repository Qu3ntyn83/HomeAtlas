"""Lagebild: was gerade Handlung braucht, auf einer Seite.

Oben „Dringend“ (ausgefallene Checks und dringende Probleme), darunter „Bei Gelegenheit“ (Hinweise, gleichartige
zusammengefasst), dazu was gerade läuft: Aufträge, Wartung, Sicherungen. Quittiertes, Geräte in Wartung und Gäste
tauchen in den Listen nicht auf. Die Daten kommen aus denselben Quellen wie Überwachung, Patchstand und Aufgaben.
"""
from fastapi import APIRouter

from . import alarm, db, monitor, reports, tasks, types

router = APIRouter()
GROUPED = {"security": ("Sicherheitsupdates", "{n} Rechner mit Sicherheitsupdates", "1 Rechner mit Sicherheitsupdates"),
           "reboot": ("Neustart", "{n} Rechner warten auf einen Neustart", "1 Rechner wartet auf einen Neustart"),
           "updates": ("Updates", "{n} Rechner mit offenen Updates", "1 Rechner mit offenen Updates")}


def _plural(n, one, many):
    return one if n == 1 else many.format(n=n)


def forecast(device_id, key, limit, now=None):
    """Tage, bis die Kennzahl bei gleichbleibendem Anstieg die Grenze erreicht – oder None. Grundlage: die letzten sieben Tage."""
    now = int(now or db.now())
    rows = db.q("SELECT ts, v FROM metrics WHERE device_id=? AND key=? AND ts>=? ORDER BY ts", (device_id, key, now - 7 * 86400))
    if len(rows) < 6 or rows[-1]["ts"] - rows[0]["ts"] < 2 * 86400:
        return None                                          # zu wenig Verlauf für eine ehrliche Aussage
    n = len(rows)
    mx, my = sum(r["ts"] for r in rows) / n, sum(r["v"] for r in rows) / n
    den = sum((r["ts"] - mx) ** 2 for r in rows)
    if not den:
        return None
    slope = sum((r["ts"] - mx) * (r["v"] - my) for r in rows) / den * 86400      # Punkte je Tag
    cur = rows[-1]["v"]
    if slope < 0.05 or cur >= limit:
        return None
    days = (limit - cur) / slope
    return round(days) if days <= 180 else None


def _days(n):
    return "morgen" if n <= 1 else f"in etwa {n} Tagen" if n < 21 else f"in etwa {round(n / 7)} Wochen"


def build(now=None):
    now = now or db.now()
    devs = {d["id"]: d for d in db.q("SELECT id, name, type, status, parent_id, meta, guest FROM devices WHERE coalesce(guest,0)=0")}
    real = [d for d in devs.values() if types.base(d["type"]) not in ("group", "patchpanel", "shelf", "blank", "cablemgmt")]
    maint = {d["id"]: alarm.in_maintenance(d, now, devs) for d in real}
    urgent, soon, grouped, hit = [], [], {}, set()
    for c in monitor.light():
        d = devs.get(c.get("device_id"))
        if not (c.get("enabled") and c.get("status") == "down" and c.get("ever_up")) or c.get("ack") or (c.get("device_id") and not d) or (d and maint.get(d["id"])):
            continue
        par = devs.get(d.get("parent_id")) if d else None
        ctx = f"läuft auf {par['name']}, der Host ist {'erreichbar' if par.get('status') == 'online' else 'nicht erreichbar'}" if par and par["type"] != "group" else ""
        urgent.append({"kind": "check", "check_id": c["id"], "device_id": c.get("device_id"), "since": c.get("since"),
                       "title": f"{d['name'] if d else c['name']} · {c['name']} ausgefallen" if d else f"{c['name']} ausgefallen",
                       "detail": " · ".join(x for x in (c.get("last_error") or "", ctx) if x)})
        hit.add(c.get("device_id"))
    for t in tasks.derived(now):
        did = t.get("device_id")
        if did and (did not in devs or maint.get(did)):
            continue
        parts = t["key"].split(":", 2)
        pkey = parts[2] if parts[0] in ("rep", "port") and len(parts) == 3 else None
        name = devs[did]["name"] if did in devs else ""
        if parts[0] == "rep" and pkey in GROUPED:
            grouped.setdefault(pkey, []).append({"id": did, "name": name})
            continue
        item = {"kind": "problem", "device_id": did, "ack_key": pkey if parts[0] in ("rep", "port") else None, "view": t.get("view"),
                "title": f"{name} · {t['detail']}" if name and t.get("detail") else t["title"], "detail": t["title"] if name and t.get("detail") else t.get("detail") or ""}
        if parts[0] == "rep" and pkey and pkey.startswith("disk:"):
            th = reports.thresholds(devs[did].get("meta"))
            lim = 100 if t["level"] == "bad" else th["disk_bad"] or 100
            days = forecast(did, pkey, lim, now)
            if days is not None:
                item["detail"] = ("voll " if lim == 100 else f"bei {lim} % ") + _days(days) + ", wenn es so weitergeht"
        (urgent if t["level"] == "bad" else soon).append(item)
        if t["level"] == "bad":
            hit.add(did)
    for key in ("security", "reboot", "updates"):
        g = grouped.get(key)
        if key == "updates" and g:                           # wer schon unter Sicherheitsupdates steht, nicht doppelt nennen
            sec = {x["id"] for x in grouped.get("security", [])}
            g = [x for x in g if x["id"] not in sec]
        if g:
            soon.insert(0 if key == "security" else len(soon), {"kind": "group", "group": key, "view": "patch", "devices": g[:12],
                                                               "title": _plural(len(g), GROUPED[key][2], GROUPED[key][1]),
                                                               "detail": ", ".join(x["name"] for x in g[:4]) + (" …" if len(g) > 4 else "")})
    finds = db.one("SELECT count(*) n FROM discoveries WHERE state='pending'")["n"]
    if finds:
        soon.append({"kind": "finds", "view": "finds", "title": _plural(finds, "1 neuer Fund im Netz", "{n} neue Funde im Netz"), "detail": "übernehmen, als Gast ausblenden oder ignorieren"})
    for t in tasks.listing(now)["tasks"]:
        if t["state"] == "overdue":
            soon.append({"kind": "task", "view": "tasks", "title": f"Aufgabe überfällig: {t['title']}", "detail": "", "device_id": t.get("device_id")})
    running = [{"device_id": j["device_id"], "device": devs[j["device_id"]]["name"], "action": j["action"], "status": j["status"], "since": j["sent"] or j["created"]}
               for j in db.q("SELECT * FROM jobs WHERE status IN ('pending','sent') ORDER BY id") if j["device_id"] in devs]
    in_maint = sorted(({"device_id": d["id"], "device": d["name"], "until": (d.get("meta") or {}).get("maint_until")} for d in real
                       if ((d.get("meta") or {}).get("maint_until") or 0) > now), key=lambda x: x["until"])
    backup = None
    try:
        from . import protect
        o = protect.overview(now)
        if o["rows"]:
            last = max((r["last_ok"] or 0 for r in o["rows"]), default=0)
            backup = {"ok": o["counts"]["ok"], "warn": o["counts"]["warn"], "bad": o["counts"]["bad"], "last_ok": last or None, "missing": len(o["missing"])}
    except Exception:  # noqa: BLE001 – ohne Backup-Anbindung bleibt die Kachel leer
        pass
    urgent.sort(key=lambda x: (x["kind"] != "check", x.get("since") or 0))
    return {"now": now, "devices": len(real), "affected": len({x for x in hit if x}), "urgent": urgent[:30], "soon": soon[:30],
            "more": max(0, len(urgent) - 30) + max(0, len(soon) - 30), "running": running, "maint": in_maint, "backup": backup}


@router.get("/api/lagebild")
def get_lagebild():
    return build()
