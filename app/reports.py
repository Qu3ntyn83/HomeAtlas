"""Zustand der Hosts: Patchstand, Plattenplatz, Dienste – gemeldet von kleinen Skripten auf den Hosts.

Die Melder (static/report/) schicken ihren Stand per POST /api/report mit einem API-Schlüssel (Recht „Melden“).
HomeAtlas greift dafür nie selbst auf die Hosts zu. Gespeichert wird je Gerät eine Kurzfassung in meta.report
(für Karte, Dashboard und Benachrichtigung) und der volle letzte Bericht in der Tabelle reports.

Probleme: offene Sicherheitsupdates, ausstehender Neustart, volle Platte, fehlgeschlagene Dienste,
falsche Uhrzeit und ausbleibende Meldungen. Für jedes neu aufgetretene Problem geht einmal eine Nachricht raus.
"""
import json

from fastapi import APIRouter, Body, HTTPException

from . import db

router = APIRouter()
SKEW_MAX = 120
LOG_KEEP = 86400                # so lange steht ein Logtreffer als Hinweis im Patchstand
LOG_QUIET = 3600                # frühestens nach dieser Zeit meldet dasselbe Muster erneut
# Ab Werk; einstellbar unter Patchstand → Schwellwerte (Einstellungen th_*) und je Gerät (meta.thresholds). 0 = Prüfung aus.
TH = {"disk_warn": 85, "disk_bad": 92, "temp_warn": 80, "temp_bad": 95, "dtemp_warn": 55, "dtemp_bad": 65, "wear_warn": 90, "mem_warn": 0, "load_warn": 0}
MAX_PKGS = 200


def _int(v, lo=0, hi=10 ** 9):
    try:
        return max(lo, min(hi, int(float(v))))
    except (TypeError, ValueError):
        return None


def _s(v, n=120):
    return str(v or "").strip()[:n]


def thresholds(meta=None, settings=None):
    """Geltende Schwellwerte: ab Werk, überschrieben von den Einstellungen, überschrieben vom Gerät."""
    st = settings if settings is not None else db.settings()
    own = (meta or {}).get("thresholds") or {}
    out = {}
    for k, d in TH.items():
        v = _int(own.get(k), 0, 10000) if own.get(k) not in (None, "") else None
        if v is None:
            v = _int(st.get("th_" + k), 0, 10000)
        out[k] = d if v is None else v
    return out


def _opt(v, lo=0, hi=10 ** 9):
    return _int(v, lo, hi) if v is not None else None


def _health(h):
    h = h if isinstance(h, dict) else {}
    smart = [{"dev": _s(x.get("dev"), 30), "model": _s(x.get("model"), 60), "serial": _s(x.get("serial"), 40),
              "ok": x.get("ok") if isinstance(x.get("ok"), bool) else None, "temp": _opt(x.get("temp"), 0, 200),
              "realloc": _opt(x.get("realloc")), "pending": _opt(x.get("pending")), "wear": _opt(x.get("wear"), 0, 1000),
              "media": _opt(x.get("media")), "hours": _opt(x.get("hours"))}
             for x in (h.get("smart") or [])[:60] if isinstance(x, dict) and x.get("dev")]
    pools = [{"name": _s(x.get("name"), 60), "kind": _s(x.get("kind"), 20), "state": _s(x.get("state"), 20).upper()}
             for x in (h.get("pools") or [])[:40] if isinstance(x, dict) and x.get("name")]
    return {"smart": smart, "pools": pools, "temp": _opt(h.get("temp"), 0, 200)}


def _hw(h):
    if not isinstance(h, dict):
        return None
    out = {k: _s(h.get(k), 80) for k in ("vendor", "model", "serial", "board", "bios", "cpu", "virt")}
    out.update({"cores": _opt(h.get("cores"), 0, 4096), "ram_mb": _opt(h.get("ram_mb")),
                "disks": [{"name": _s(x.get("name"), 30), "size_gb": _opt(x.get("size_gb")), "rota": bool(x.get("rota")),
                           "model": _s(x.get("model"), 60), "serial": _s(x.get("serial"), 40)}
                          for x in (h.get("disks") or [])[:60] if isinstance(x, dict) and x.get("name")],
                "nics": [{"name": _s(x.get("name"), 30), "mac": _s(x.get("mac"), 20).lower(), "speed": _opt(x.get("speed"), 0, 10 ** 7)}
                         for x in (h.get("nics") or [])[:40] if isinstance(x, dict) and x.get("name")]})
    return out if any(v for v in out.values()) else None


def normalize(d, now):
    """Eingehenden Bericht prüfen und auf feste Felder kürzen – ein Melder soll nichts Beliebiges ablegen können."""
    if not isinstance(d, dict):
        raise HTTPException(400, "Bericht muss ein JSON-Objekt sein")
    host = _s(d.get("host"), 80)
    if not host:
        raise HTTPException(400, "host fehlt")
    up = d.get("updates") if isinstance(d.get("updates"), dict) else {}
    pkgs = [{"name": _s(p.get("name")), "from": _s(p.get("from"), 60), "to": _s(p.get("to"), 60), "security": bool(p.get("security"))}
            for p in (up.get("packages") or [])[:MAX_PKGS] if isinstance(p, dict) and p.get("name")]
    disks = [{"mount": _s(x.get("mount"), 80), "used_pct": _int(x.get("used_pct"), 0, 100), "size_gb": _int(x.get("size_gb"))}
             for x in (d.get("disks") or [])[:40] if isinstance(x, dict) and x.get("mount") and _int(x.get("used_pct"), 0, 100) is not None]
    sent = d.get("now")
    try:
        skew = round(now - float(sent)) if sent else None
    except (TypeError, ValueError):
        skew = None
    return {"host": host, "ips": [_s(i, 45) for i in (d.get("ips") or [])[:20] if i], "os": _s(d.get("os")), "kernel": _s(d.get("kernel"), 80),
            "agent": _s(d.get("agent"), 40), "interval_h": _int(d.get("interval_h"), 1, 24 * 14) or 24,
            # Abstand der Meldungen in Minuten; ältere Melder schicken nur Stunden
            "interval_min": _int(d.get("interval_min"), 1, 60 * 24 * 14) or (_int(d.get("interval_h"), 1, 24 * 14) or 24) * 60,
            "updates": {"total": _int(up.get("total")) if up.get("total") is not None else (len(pkgs) if pkgs else None),
                        "security": _int(up.get("security")) if up.get("security") is not None else None,
                        "reboot": bool(up.get("reboot")), "manager": _s(up.get("manager"), 30), "error": _s(up.get("error"), 200),
                        # wann der Melder die Paketliste zuletzt geprüft hat (er meldet öfter, als er Pakete prüft)
                        "checked": _int(up.get("checked"), 0, int(now) + 86400),
                        "packages": pkgs},
            "disks": disks, "failed_units": [_s(u, 100) for u in (d.get("failed_units") or [])[:40] if u],
            "load": _int((d.get("load") or {}).get("pct"), 0, 10000) if isinstance(d.get("load"), dict) else None,
            "mem_pct": _int(d.get("mem_pct"), 0, 100), "uptime_h": _int(d.get("uptime_h")), "skew": skew,
            "health": _health(d.get("health")), "hw": _hw(d.get("hw")),
            # was der Melder laut eigener Konfiguration auf Zuruf ausführen darf
            "can": {k: bool((d.get("can") or {}).get(k)) for k in ("update", "reboot")} if isinstance(d.get("can"), dict) else {},
            "procs": [{"name": _s(x.get("name"), 80), "kind": "unit" if x.get("kind") == "unit" else "proc", "ok": x.get("ok") if isinstance(x.get("ok"), bool) else None}
                      for x in (d.get("procs") or [])[:60] if isinstance(x, dict) and x.get("name")],
            "logs": [{"name": _s(x.get("name"), 80), "count": _int(x.get("count"), 1, 10 ** 6) or 1, "last": _s(x.get("last"), 200)}
                     for x in (d.get("logs") or [])[:40] if isinstance(x, dict) and x.get("name")],
            # Verbindungen je Container ins Internet (nur Docker-Hosts): Name, Ziel, Port, Protokoll
            "conns": [{"c": _s(x.get("c"), 80), "dst": _s(x.get("dst"), 45), "dport": _int(x.get("dport"), 0, 65535) or 0,
                       "proto": _s(x.get("proto"), 8).lower(), "bytes": _int(x.get("bytes"), 0, 10 ** 15) or 0}
                      for x in (d.get("conns") or [])[:400] if isinstance(x, dict) and x.get("c") and x.get("dst")]}


def find_device(rep, device_id=None):
    if device_id:
        return db.one("SELECT * FROM devices WHERE id=?", (device_id,))
    for ip in rep["ips"]:
        d = db.one("SELECT * FROM devices WHERE ip=? ORDER BY parent_id IS NOT NULL, id LIMIT 1", (ip,))
        if d:
            return d
    h = rep["host"].lower()
    return db.one("SELECT * FROM devices WHERE lower(hostname)=? OR lower(name)=? OR lower(hostname)=? ORDER BY id LIMIT 1",
                  (h, h, h.split(".")[0]))


def summary(rep, received):
    u = rep["updates"]
    return {"received": received, "os": rep["os"], "kernel": rep["kernel"], "agent": rep["agent"], "interval_h": rep["interval_h"],
            "interval_min": rep["interval_min"], "updates_checked": u.get("checked"),
            "updates": u["total"], "security": u["security"], "reboot": u["reboot"], "manager": u["manager"], "update_error": u["error"],
            "disks": rep["disks"], "failed_units": rep["failed_units"], "load": rep["load"], "mem_pct": rep["mem_pct"],
            "uptime_h": rep["uptime_h"], "skew": rep["skew"], "health": rep.get("health") or {}, "can": rep.get("can") or {}, "procs": rep.get("procs") or [], "logs": []}


def stale_after(r):
    """Sekunden, nach denen ein Melder als stumm gilt: zwei ausgelassene Meldungen plus Luft (10 Minuten bis eine Stunde)."""
    step = (r.get("interval_min") or (r.get("interval_h") or 24) * 60) * 60
    return 2 * step + max(600, min(3600, step))


def problems(r, now, th=None):
    """[(schlüssel, stufe, text)] aus einer Kurzfassung. stufe: 'bad' oder 'warn'. th: Schwellwerte des Geräts."""
    if not r:
        return []
    th = th or thresholds()
    out = []

    def over(v, warn, bad=0):
        """'bad', 'warn' oder None. Eine Schwelle von 0 ist abgeschaltet."""
        v = v or 0
        return "bad" if bad and v >= bad else "warn" if warn and v >= warn else None
    if now - (r.get("received") or 0) > stale_after(r):
        return [("stale", "bad", "meldet sich nicht mehr")]
    if r.get("security"):
        out.append(("security", "bad", f"{r['security']} Sicherheitsupdate{'s' if r['security'] != 1 else ''} offen"))
    elif r.get("updates"):
        out.append(("updates", "warn", f"{r['updates']} Update{'s' if r['updates'] != 1 else ''} offen"))
    if r.get("update_error"):
        out.append(("update_error", "warn", "Updates nicht prüfbar: " + r["update_error"]))
    if r.get("reboot"):
        out.append(("reboot", "warn", "Neustart steht aus"))
    for d in r.get("disks") or []:
        lvl = over(d["used_pct"], th["disk_warn"], th["disk_bad"])
        if lvl:
            out.append(("disk:" + d["mount"], lvl, f"{d['mount']} zu {d['used_pct']} % voll"))
    if over(r.get("mem_pct"), th["mem_warn"]):
        out.append(("mem", "warn", f"Arbeitsspeicher zu {r['mem_pct']} % belegt"))
    if over(r.get("load"), th["load_warn"]):
        out.append(("load", "warn", f"Last bei {r['load']} %"))
    if r.get("failed_units"):
        n = len(r["failed_units"])
        out.append(("units", "bad", f"{n} Dienst{'e' if n != 1 else ''} fehlgeschlagen: " + ", ".join(r["failed_units"][:3]) + (" …" if n > 3 else "")))
    for x in r.get("procs") or []:
        if x.get("ok") is False:
            out.append(("proc:" + x["name"], "bad", f"{'Dienst' if x.get('kind') == 'unit' else 'Prozess'} {x['name']} läuft nicht"))
    for x in r.get("logs") or []:
        if now - (x.get("at") or 0) < LOG_KEEP:
            out.append(("log:" + x["name"], "warn", f"Log „{x['name']}“: {x['count']} Treffer" + (f", zuletzt: {x['last']}" if x.get("last") else "")))
    h = r.get("health") or {}
    for x in h.get("smart") or []:
        label = f"Platte {x['dev']}" + (f" ({x['model']})" if x.get("model") else "")
        if x.get("ok") is False:
            out.append(("smart:" + x["dev"], "bad", f"{label} meldet einen SMART-Fehler"))
        elif (x.get("realloc") or 0) > 0 or (x.get("pending") or 0) > 0 or (x.get("media") or 0) > 0:
            n = (x.get("realloc") or 0) + (x.get("pending") or 0) + (x.get("media") or 0)
            out.append(("smartwarn:" + x["dev"], "warn", f"{label}: {n} defekte oder unsichere Sektoren"))
        if over(x.get("wear"), th["wear_warn"]):
            out.append(("wear:" + x["dev"], "warn", f"{label}: Lebensdauer zu {x['wear']} % verbraucht"))
        lvl = over(x.get("temp"), th["dtemp_warn"], th["dtemp_bad"])
        if lvl:
            out.append(("dtemp:" + x["dev"], lvl, f"{label} ist {x['temp']} °C warm"))
    for p in h.get("pools") or []:
        if p.get("state") and p["state"] != "ONLINE":
            what = "ZFS-Pool" if p.get("kind") == "zfs" else "RAID"
            out.append(("pool:" + p["name"], "bad", f"{what} {p['name']} ist nicht in Ordnung ({p['state'].lower()})"))
    lvl = over(h.get("temp"), th["temp_warn"], th["temp_bad"])
    if lvl:
        out.append(("temp", lvl, f"Temperatur {h['temp']} °C"))
    if r.get("skew") is not None and abs(r["skew"]) > SKEW_MAX:
        out.append(("skew", "warn", f"Uhr weicht um {abs(r['skew'])} s ab"))
    return out


def _logs(dev, meta, hits, prev, now):
    """Logtreffer sind Ereignisse: sie stehen 24 Stunden im Zustand (Treffer aufsummiert) und gehen sofort als Nachricht raus,
    je Muster höchstens einmal je Stunde."""
    from . import alarm, monitor
    keep = {x["name"]: dict(x) for x in prev if now - (x.get("at") or 0) < LOG_KEEP}
    told = {k: t for k, t in (meta.get("log_told") or {}).items() if now - t < LOG_QUIET}
    for h in hits:
        old = keep.get(h["name"])
        keep[h["name"]] = {"name": h["name"], "count": h["count"] + (old["count"] if old else 0), "last": h["last"], "at": now}
        if h["name"] not in told and not alarm.in_maintenance(dev, now):
            told[h["name"]] = now
            monitor.queue(f"📜 {dev['name']}: Log „{h['name']}“ {h['count']} Treffer" + (f" – {h['last']}" if h["last"] else ""), monitor.area_of(dev), "down")
    meta["report"]["logs"] = list(keep.values())[:40]
    meta["log_told"] = told
    if not told:
        meta.pop("log_told")
    return meta


def _tell(dev, meta, now, counted=False):
    """Neu aufgetretene Probleme einmal melden; verschwundene wieder freigeben.
    counted: der Aufruf kommt von einer neuen Meldung (dann zählt die Bestätigung mit), sonst vom Minutentakt des Planers."""
    from . import alarm, monitor
    r = meta.get("report") or {}
    cur = {k: t for k, lvl, t in problems(r, now, thresholds(meta)) if lvl == "bad" or k in ("reboot",)}
    alarm.prune_ack(meta, {k for k, _, _ in problems(r, now, thresholds(meta))})
    fast = (r.get("interval_min") or 1440) <= alarm.FAST_MIN
    if counted:
        ready = alarm.confirm(meta, set(cur), fast)
    else:
        seen = meta.get("report_seen") or {}
        ready = {k for k in cur if not fast or seen.get(k, 0) >= alarm.CONFIRM or k.startswith(alarm.URGENT)}
    if alarm.in_maintenance(dev, now):                      # in Wartung: nichts melden, nichts als gemeldet merken
        return meta
    told = set(meta.get("report_told") or [])
    hold = alarm.still_told(meta, set(cur), fast)            # fehlt erst kurz: noch nicht als behoben werten
    for k in sorted(ready - told):
        monitor.queue(f"🩺 {dev['name']}: {cur[k]}", monitor.area_of(dev), "down")
    if "stale" in told and "stale" not in cur:
        monitor.queue(f"✅ {dev['name']}: meldet sich wieder", monitor.area_of(dev), "up")
    meta["report_told"] = sorted((told & set(cur)) | ready | hold)
    return meta


def store(rep, device_id=None):
    now = db.now()
    dev = find_device(rep, device_id)
    key = ("device_id=?", (dev["id"],)) if dev else ("device_id IS NULL AND host=?", (rep["host"],))
    db.x(f"DELETE FROM reports WHERE {key[0]}", key[1])
    if dev:                                                  # ein früher nicht zugeordneter Bericht dieses Hosts ist damit erledigt
        db.x("DELETE FROM reports WHERE device_id IS NULL AND host=?", (rep["host"],))
    db.x("INSERT INTO reports(device_id,host,ips,received,data) VALUES(?,?,?,?,?)",
         (dev["id"] if dev else None, rep["host"], json.dumps(rep["ips"]), now, json.dumps(rep, ensure_ascii=False)))
    if not dev:
        return {"ok": True, "matched": False,
                "hint": "Kein Gerät mit dieser Adresse oder diesem Namen. In HomeAtlas unter Patchstand zuordnen oder das Gerät anlegen."}
    meta = dict(dev.get("meta") or {})
    prev_logs = ((meta.get("report") or {}).get("logs")) or []
    meta["report"] = summary(rep, now)
    meta = _logs(dev, meta, rep.get("logs") or [], prev_logs, now)
    if rep.get("hw"):
        meta["inventory"] = {**rep["hw"], "seen": now}
    patch = {"meta": _tell(dev, meta, now, counted=True)}
    hw = rep.get("hw") or {}                                 # Doku füllen, aber nichts überschreiben, was schon dasteht
    if hw.get("model") and not dev.get("model") and not hw.get("virt"):
        patch["model"] = " ".join(x for x in (hw.get("vendor"), hw["model"]) if x)[:120]
    if rep["os"] and not dev.get("os"):
        patch["os"] = rep["os"]
    db.update("devices", dev["id"], patch)
    from . import flows, metrics
    metrics.record(dev["id"], rep, now)
    flows.from_report(dev, rep.get("conns"), now)
    out = {"ok": True, "matched": True, "device": dev["name"], "problems": [t for _, _, t in problems(meta["report"], now, thresholds(meta))]}
    from . import jobs
    job = jobs.next_for(dev["id"], rep.get("can"))
    if job:
        out["job"] = job
    return out


def tick():
    """Ausbleibende Meldungen bemerken (läuft im Minutentakt des Planers)."""
    now = db.now()
    for dev in db.q("SELECT * FROM devices WHERE meta LIKE '%\"report\"%'"):
        meta = dict(dev.get("meta") or {})
        if not meta.get("report"):
            continue
        before = list(meta.get("report_told") or [])
        meta = _tell(dev, meta, now)
        if meta["report_told"] != before:
            db.update("devices", dev["id"], {"meta": meta})


@router.post("/api/report")
def post_report(data: dict = Body(...)):
    dev_id = _int(data.get("device_id"), 1) if data.get("device_id") else None
    return store(normalize(data, db.now()), dev_id)


@router.put("/api/devices/{device_id}/thresholds")
def put_thresholds(device_id: int, data: dict = Body(...)):
    """Eigene Schwellwerte eines Geräts. Ein leeres Feld gilt wieder der allgemeine Wert."""
    dev = db.one("SELECT * FROM devices WHERE id=?", (device_id,))
    if not dev:
        raise HTTPException(404, "Gerät nicht gefunden")
    own = {k: _int(data[k], 0, 10000) for k in TH if data.get(k) not in (None, "") and _int(data[k], 0, 10000) is not None}
    meta = dict(dev.get("meta") or {})
    if own:
        meta["thresholds"] = own
    else:
        meta.pop("thresholds", None)
    db.update("devices", device_id, {"meta": _tell(dev, meta, db.now()) if meta.get("report") else meta})
    return {"ok": True, "thresholds": thresholds(meta)}


EXPECT = {"hypervisor", "server", "vm", "lxc", "workstation", "client", "nas"}       # hier lohnt ein Melder


@router.get("/api/patchstate")
def patchstate():
    """Eine Zeile je Gerät mit bekanntem Stand, dazu Geräte ohne Stand und Melder ohne Gerät."""
    from . import sources, types, updates
    now = db.now()
    from . import alarm, jobs
    rows, unknown, st = [], [], db.settings()
    all_devs = db.q("SELECT id, name, type, os, ip, status, parent_id, meta, ext_id, integration_id, guest FROM devices WHERE coalesce(guest,0)=0 ORDER BY name COLLATE NOCASE")
    devs = {d["id"]: d for d in all_devs}
    for d in all_devs:
        meta = d.get("meta") or {}
        rep, fw = meta.get("report"), updates.pending(d)
        if not rep and not (meta.get("updates") or []) and not meta.get("eol") and not meta.get("port_problems"):
            if types.base(d["type"]) in EXPECT:
                unknown.append({"id": d["id"], "name": d["name"], "type": d["type"], "ip": d["ip"]})
            continue
        ack = meta.get("report_ack") or {}
        probs = [{"key": k, "level": lvl, "text": t, "ack": k in ack} for k, lvl, t in problems(rep, now, thresholds(meta, st)) + sources.eol_problems(meta)]
        probs += [{"key": p[0], "level": p[1], "text": p[2], "ack": p[0] in ack} for p in meta.get("port_problems") or []]
        probs += [{"key": "fw:" + u["key"], "level": "warn",
                   "text": f"{u.get('title') or 'Update'}: " + (f"{u.get('installed') or '?'} → {u['latest']}" if u.get("latest") else f"{u.get('count') or ''} Pakete".strip())}
                  for u in fw]
        rows.append({"id": d["id"], "name": d["name"], "type": d["type"], "os": (rep or {}).get("os") or d.get("os"),
                     "source": "melder" if rep else "anbindung", "report": rep, "firmware": len(fw), "problems": probs,
                     "maint": alarm.in_maintenance(d, now, devs) or None, "job": jobs.latest(d["id"]) if rep else None,
                     "guest": d.get("integration_id") is not None and str(d.get("ext_id") or "").startswith("guest/"),
                     "level": (lambda live: "bad" if any(p["level"] == "bad" for p in live) else "warn" if live else "ok")([p for p in probs if not p.get("ack")])})
    rows.sort(key=lambda r: ({"bad": 0, "warn": 1, "ok": 2}[r["level"]], r["name"].lower()))
    orphans = [{"id": r["id"], "host": r["host"], "ips": json.loads(r["ips"] or "[]"), "received": r["received"]}
               for r in db.q("SELECT id, host, ips, received FROM reports WHERE device_id IS NULL ORDER BY host")]
    return {"rows": rows, "unknown": unknown, "orphans": orphans, "now": now,
            "counts": {k: sum(1 for r in rows if r["level"] == k) for k in ("bad", "warn", "ok")}}


@router.get("/api/reports")
def get_reports():
    """Volle Berichte (mit Paketliste) und Melder ohne Gerät."""
    rows = db.q("SELECT id, device_id, host, ips, received, data FROM reports ORDER BY host COLLATE NOCASE")
    for r in rows:
        for k in ("ips", "data"):
            try:
                r[k] = json.loads(r[k] or "null")
            except ValueError:
                r[k] = None
    return {"reports": rows, "now": db.now()}


@router.post("/api/reports/{rid}/assign")
def assign(rid: int, d: dict = Body(...)):
    """Einen Melder ohne Gerät einem Gerät zuordnen: dessen Hostname wird gesetzt, der Bericht übernommen."""
    r = db.one("SELECT * FROM reports WHERE id=?", (rid,))
    dev = db.one("SELECT * FROM devices WHERE id=?", (_int(d.get("device_id"), 1) or 0,))
    if not r or not dev:
        raise HTTPException(404, "Bericht oder Gerät nicht gefunden")
    if not dev.get("hostname"):
        db.update("devices", dev["id"], {"hostname": r["host"]})
    return store(json.loads(r["data"]), dev["id"])


@router.delete("/api/reports/{rid}")
def drop(rid: int):
    r = db.one("SELECT device_id FROM reports WHERE id=?", (rid,))
    if r and r["device_id"]:
        dev = db.one("SELECT * FROM devices WHERE id=?", (r["device_id"],))
        if dev:
            meta = dict(dev.get("meta") or {})
            meta.pop("report", None)
            meta.pop("report_told", None)
            db.update("devices", dev["id"], {"meta": meta})
    db.x("DELETE FROM reports WHERE id=?", (rid,))
    return {"ok": True}
