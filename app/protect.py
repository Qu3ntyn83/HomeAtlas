"""Backup-Status: wann wurde was zuletzt gesichert, und was wird gar nicht gesichert?

Quellen (nur lesend):
  Proxmox Backup Server – Sicherungsgruppen je Datastore (letzte Sicherung, Anzahl) und Füllstand der Datastores
  Backrest (restic)     – letzte Sicherung je Plan aus dem Verlauf der Operationen

Je Anbindung gilt ein Höchstalter (Standard 36 Stunden). Älter oder fehlgeschlagen = Problem, mit einmaliger Meldung.
Die Sicherungen von HomeAtlas selbst (System → Sicherungen) sind etwas anderes und stehen in backup.py.
"""
import base64
import json
import urllib.error
import urllib.parse

from fastapi import APIRouter, Body, HTTPException

from . import connectors, db, types, vault

router = APIRouter()
STORE_WARN, STORE_BAD = 85, 92
EXPECT = {"hypervisor", "server", "vm", "lxc", "nas", "workstation"}

connectors.KINDS.update({
    "pbs": {"label": "Proxmox Backup Server", "fields": [
        ["host", "Host/IP"], ["port", "Port", "8007"], ["token_id", "Token-ID (user@pbs!name)"], ["token_secret", "Token-Secret", "", "password"],
        ["max_age_h", "Sicherung gilt als veraltet nach … Stunden", "36"]],
        "help": "Liest je Datastore, wann jede VM, jeder Container und jeder Host zuletzt gesichert wurde, und wie voll die Datastores sind. "
                "Der Token braucht auf „/datastore“ die Rolle „DatastoreAudit“ (bei Privilege Separation dem Token selbst zuweisen)."},
    "backrest": {"label": "Backrest (restic)", "fields": [
        ["host", "Adresse (http://host:9898)"], ["port", "Port", "9898"], ["user", "Benutzer (leer, wenn ohne Anmeldung)"],
        ["password", "Passwort", "", "password"], ["max_age_h", "Sicherung gilt als veraltet nach … Stunden", "36"]],
        "help": "Liest aus dem Verlauf, wann jeder Plan zuletzt erfolgreich gesichert hat. Einen Plan ordnest du unter Backups einem Gerät zu, "
                "wenn sein Name nicht dem Gerätenamen entspricht."},
})
vault.SECRET_KEYS |= {"token_secret", "password"}


def _age_limit(integ):
    try:
        return max(1, min(24 * 90, int((integ.get("config") or {}).get("max_age_h") or 36)))
    except (TypeError, ValueError):
        return 36


def _save(integ, source, jobs):
    """Einträge einer Anbindung ersetzen. Von Hand gesetzte Gerätezuordnungen und der Merker 'gemeldet' bleiben erhalten."""
    old = {r["key"]: r for r in db.q("SELECT * FROM backup_jobs WHERE integration_id=?", (integ["id"],))}
    with db.conn() as c:
        c.execute("DELETE FROM backup_jobs WHERE integration_id=?", (integ["id"],))
        for j in jobs:
            o = old.get(j["key"]) or {}
            dev, manual = (o.get("device_id"), 1) if o.get("manual") else (j.get("device_id"), 0)
            if dev and not c.execute("SELECT 1 FROM devices WHERE id=?", (dev,)).fetchone():
                dev, manual = j.get("device_id"), 0
            c.execute("INSERT INTO backup_jobs(integration_id,source,kind,key,label,device_id,manual,last_ok,last_try,last_status,count,pct,told,seen) "
                      "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (integ["id"], source, j.get("kind") or "job", j["key"], j.get("label") or j["key"], dev, manual, j.get("last_ok"), j.get("last_try"),
                       j.get("last_status") or "", j.get("count"), j.get("pct"), o.get("told"), db.now()))
    return len(jobs)


# ---------------------------------------------------------------- Proxmox Backup Server
def pbs_parse(store, groups):
    """Gruppen eines Datastores → Einträge. Schlüssel: store/typ/id."""
    out = []
    for g in groups or []:
        typ, bid = g.get("backup-type"), str(g.get("backup-id") or "")
        if not typ or not bid:
            continue
        out.append({"key": f"{store}/{typ}/{bid}", "label": f"{ {'vm': 'VM', 'ct': 'CT', 'host': 'Host'}.get(typ, typ)} {bid}",
                    "last_ok": g.get("last-backup"), "last_try": g.get("last-backup"), "count": g.get("backup-count"),
                    "typ": typ, "bid": bid, "comment": g.get("comment") or ""})
    return out


def _pbs_device(job):
    if job["typ"] in ("vm", "ct"):
        d = db.one("SELECT id FROM devices WHERE ext_id=? ORDER BY id LIMIT 1", (f"guest/{job['bid']}",))
    else:
        h = job["bid"].lower()
        d = db.one("SELECT id FROM devices WHERE lower(hostname)=? OR lower(name)=? OR lower(hostname)=? ORDER BY id LIMIT 1", (h, h, h.split(".")[0]))
    return d["id"] if d else None


def sync_pbs(integ, get=None):
    c = integ["config"]
    scheme, host, port = connectors.endpoint(c, 8007)
    if not c.get("token_id") or not c.get("token_secret"):
        raise RuntimeError("Token-ID und Token-Secret fehlen")
    if get is None:
        connectors.reach(host, port)
        hdr = {"Authorization": f"PBSAPIToken={c['token_id'].strip()}:{c['token_secret'].strip()}"}

        def get(path):
            try:
                return connectors._get(f"{scheme}://{host}:{port}/api2/json{path}", hdr).get("data")
            except urllib.error.HTTPError as e:
                if e.code == 401:
                    raise RuntimeError("PBS: Anmeldung abgelehnt – Token-ID (user@pbs!name) und Secret prüfen") from None
                if e.code == 403:
                    raise RuntimeError("PBS: Der Token hat keine Leserechte – Rolle „DatastoreAudit“ auf /datastore zuweisen") from None
                raise
    stores = get("/admin/datastore") or []
    jobs = []
    for s in stores:
        name = s.get("store")
        if not name:
            continue
        for j in pbs_parse(name, get(f"/admin/datastore/{urllib.parse.quote(name, safe='')}/groups")):
            j["device_id"] = _pbs_device(j)
            if j["comment"]:
                j["label"] += " · " + j["comment"][:40]
            jobs.append(j)
    try:
        for u in get("/status/datastore-usage") or []:
            if u.get("store") and u.get("total"):
                jobs.append({"key": "store:" + u["store"], "kind": "store", "label": "Datastore " + u["store"],
                             "pct": round(u.get("used", 0) * 100 / u["total"]), "last_status": ""})
    except Exception:  # noqa: BLE001 – der Füllstand ist Zugabe; ohne Recht darauf bleibt der Rest nutzbar
        pass
    n = _save(integ, "pbs", jobs)
    return f"{len(stores)} Datastore(s), {sum(1 for j in jobs if j.get('kind') != 'store')} gesicherte Systeme" if n else "keine Sicherungen gefunden"


# ---------------------------------------------------------------- Backrest
def backrest_parse(operations):
    """Verlauf → je Plan die letzte erfolgreiche und die letzte Sicherung überhaupt. Zeiten kommen als Millisekunden-Text."""
    plans = {}
    for op in operations or []:
        if "operationBackup" not in op or not op.get("planId"):
            continue

        def ms(k):
            try:
                return int(op.get(k) or 0) / 1000 or None
            except (TypeError, ValueError):
                return None
        t = ms("unixTimeEndMs") or ms("unixTimeStartMs")
        if not t:
            continue
        p = plans.setdefault(op["planId"], {"key": op["planId"], "label": f"Plan {op['planId']}", "last_ok": None, "last_try": None,
                                            "last_status": "", "count": 0, "repo": op.get("repoId") or "", "instance": op.get("instanceId") or ""})
        status = str(op.get("status") or "")
        if status in ("STATUS_INPROGRESS", "STATUS_PENDING"):
            continue
        p["count"] += 1
        if status in ("STATUS_SUCCESS", "STATUS_WARNING") and t > (p["last_ok"] or 0):
            p["last_ok"] = t
        if t > (p["last_try"] or 0):
            p["last_try"] = t
            p["last_status"] = "" if status in ("STATUS_SUCCESS", "STATUS_WARNING") else (op.get("displayMessage") or status.replace("STATUS_", "").lower())[:200]
    return list(plans.values())


def sync_backrest(integ, post=None):
    c = integ["config"]
    scheme, host, port = connectors.endpoint(c, 9898, "http")
    if post is None:
        connectors.reach(host, port)
        hdr = {"Content-Type": "application/json"}
        if c.get("user"):
            hdr["Authorization"] = "Basic " + base64.b64encode(f"{c['user']}:{c.get('password') or ''}".encode()).decode()

        def post(path, body):
            import urllib.request
            req = urllib.request.Request(f"{scheme}://{host}:{port}{path}", data=json.dumps(body).encode(), method="POST", headers=hdr)
            try:
                with connectors._OPENER.open(req, timeout=30) as r:
                    return json.loads(r.read().decode() or "{}")
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):
                    raise RuntimeError("Backrest: Anmeldung abgelehnt – Benutzer und Passwort prüfen") from None
                raise
    jobs = backrest_parse(post("/v1.Backrest/GetOperations", {"selector": {}}).get("operations"))   # leerer Body: Backrest meldet "empty selector"
    for j in jobs:
        names = [x.lower() for x in (j["key"], j["instance"]) if x]
        d = next((x for n in names for x in [db.one("SELECT id FROM devices WHERE lower(name)=? OR lower(hostname)=? ORDER BY id LIMIT 1", (n, n))] if x), None)
        j["device_id"] = d["id"] if d else None
        if j["repo"]:
            j["label"] += f" → {j['repo']}"
    _save(integ, "backrest", jobs)
    return f"{len(jobs)} Pläne" if jobs else "keine Sicherungen im Verlauf gefunden"


connectors.SYNC.update({"pbs": sync_pbs, "backrest": sync_backrest})


# ---------------------------------------------------------------- Auswertung
def job_problem(j, limit_h, now):
    """(stufe, text) oder None."""
    if j["kind"] == "store":
        p = j.get("pct") or 0
        return ("bad" if p >= STORE_BAD else "warn", f"{j['label']} zu {p} % voll") if p >= STORE_WARN else None
    if j.get("last_status"):
        return "bad", f"letzte Sicherung fehlgeschlagen ({j['last_status']})"
    if not j.get("last_ok"):
        return "bad", "noch nie erfolgreich gesichert"
    age = now - j["last_ok"]
    if age > limit_h * 3600:
        d = age / 86400
        return "bad", f"letzte Sicherung vor {d:.0f} Tagen" if d >= 2 else f"letzte Sicherung vor {age / 3600:.0f} Stunden"
    return None


def overview(now=None):
    now = now or db.now()
    integs = {i["id"]: i for i in db.q("SELECT * FROM integrations WHERE kind IN ('pbs','backrest')")}
    devs = {d["id"]: d for d in db.q("SELECT id, name, type, parent_id FROM devices")}
    rows, covered = [], set()
    for j in db.q("SELECT * FROM backup_jobs ORDER BY kind DESC, label COLLATE NOCASE"):
        integ = integs.get(j["integration_id"])
        if not integ or not integ.get("enabled"):
            continue
        prob = job_problem(j, _age_limit(integ), now)
        d = devs.get(j.get("device_id"))
        if d and j["kind"] != "store":
            covered.add(d["id"])
        rows.append({**{k: j.get(k) for k in ("id", "source", "kind", "key", "label", "device_id", "manual", "last_ok", "last_try", "count", "pct")},
                     "device": d["name"] if d else None, "level": prob[0] if prob else "ok", "problem": prob[1] if prob else "",
                     "integration": integ.get("name") or connectors.KINDS[integ["kind"]]["label"]})
    rows.sort(key=lambda r: ({"bad": 0, "warn": 1, "ok": 2}[r["level"]], r["kind"] != "store", (r["device"] or r["label"]).lower()))
    missing = []
    if any(i.get("enabled") for i in integs.values()):
        missing = [{"id": d["id"], "name": d["name"], "type": d["type"]} for d in devs.values()
                   if types.base(d["type"]) in EXPECT and d["id"] not in covered]
        missing.sort(key=lambda d: d["name"].lower())
    return {"rows": rows, "missing": missing, "now": now, "sources": sorted({i["kind"] for i in integs.values() if i.get("enabled")}),
            "counts": {k: sum(1 for r in rows if r["level"] == k) for k in ("bad", "warn", "ok")}}


def derived(now=None):
    """Für Aufgaben und Lage: ein Eintrag je Problem."""
    out = []
    for r in overview(now)["rows"]:
        if r["level"] == "ok":
            continue
        who = r["device"] or r["label"]
        out.append({"key": f"bk:{r['id']}", "title": ("Platz im Backup-Speicher schaffen: " if r["kind"] == "store" else "Sicherung prüfen: ") + who,
                    "detail": r["problem"], "level": r["level"], "device_id": r["device_id"], "view": "backups"})
    return out


def for_device(dev_id, now=None):
    return [r for r in overview(now)["rows"] if r["device_id"] == dev_id and r["kind"] != "store"]


def tick():
    """Neu aufgetretene Probleme einmal melden (läuft nach jedem Abgleich über den Planer)."""
    from . import monitor
    for r in overview()["rows"]:
        mark = r["problem"].split(" vor ")[0] if r["level"] == "bad" else ""        # 'vor 3 Tagen' → jeden Tag neu wäre Lärm
        cur = db.one("SELECT told FROM backup_jobs WHERE id=?", (r["id"],))
        if cur is None or (cur["told"] or "") == mark:
            continue
        if mark:
            d = db.one("SELECT * FROM devices WHERE id=?", (r["device_id"],)) if r["device_id"] else None
            monitor.queue(f"💾 {r['device'] or r['label']}: {r['problem']}", monitor.area_of(d) if d else "storage", "down")
        db.x("UPDATE backup_jobs SET told=? WHERE id=?", (mark, r["id"]))


@router.get("/api/backupstate")
def get_state():
    return overview()


@router.post("/api/backupstate/{jid}/assign")
def assign(jid: int, d: dict = Body(...)):
    """Einen Eintrag von Hand einem Gerät zuordnen (leer = Zuordnung wieder dem Abgleich überlassen)."""
    if not db.one("SELECT id FROM backup_jobs WHERE id=?", (jid,)):
        raise HTTPException(404, "Eintrag nicht gefunden")
    dev = d.get("device_id")
    if dev in (None, "", 0, "0"):
        db.x("UPDATE backup_jobs SET device_id=NULL, manual=0 WHERE id=?", (jid,))
    else:
        if not db.one("SELECT id FROM devices WHERE id=?", (int(dev),)):
            raise HTTPException(400, "Gerät nicht gefunden")
        db.x("UPDATE backup_jobs SET device_id=?, manual=1 WHERE id=?", (int(dev), jid))
    return {"ok": True}
