"""Aufträge: Updates einspielen und neu starten, ausgelöst per Klick.

Linux-Rechner  HomeAtlas greift nicht selbst zu. Der Klick legt einen Auftrag ab, der Melder holt ihn mit seiner nächsten
               Meldung ab, führt ihn aus und meldet das Ergebnis zurück. Der Melder kennt nur zwei fest eingebaute
               Aktionen (Pakete aktualisieren, neu starten) und führt sie nur aus, wenn es auf dem Rechner selbst
               freigegeben ist (ALLOW_UPDATE=1, ALLOW_REBOOT=1 in /etc/homeatlas-report.conf).
Container      Über Dockhand: HomeAtlas liest dort die anstehenden Image-Updates und stößt das Update in Dockhand an.
               Das Update selbst macht Dockhand.

Auslösen darf nur ein Admin in der Oberfläche, kein API-Schlüssel. Jeder Auftrag steht im Schreibprotokoll.
"""
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from fastapi import APIRouter, Body, HTTPException

from . import audit, connectors, db, reports, updates

router = APIRouter()
ACTIONS = {"update": "Updates einspielen", "reboot": "Neu starten"}
STALE_S = 6 * 3600
OUT_MAX = 8000
SELF = ("dockhand", "homeatlas")           # diese Container aktualisiert HomeAtlas nicht über Dockhand


def _row(j, full=False):
    out = {k: j[k] for k in ("id", "device_id", "action", "status", "created", "sent", "finished", "rc", "by")}
    out["reboot"] = bool(j["reboot"])
    out["snapshot"] = j.get("snapshot") or None
    if full:
        out["output"] = j.get("output") or ""
    return out


def latest(device_id):
    j = db.one("SELECT * FROM jobs WHERE device_id=? ORDER BY id DESC LIMIT 1", (device_id,))
    return _row(j) if j else None


def snapshot(dev, post=None):
    """Snapshot eines Proxmox-Gasts vor dem Update. Gibt den Namen zurück."""
    integ = db.one("SELECT * FROM integrations WHERE id=?", (dev.get("integration_id") or 0,))
    if not integ or integ["kind"] != "proxmox" or not str(dev.get("ext_id") or "").startswith("guest/"):
        raise HTTPException(400, "Snapshot geht nur bei Gästen aus einer Proxmox-Anbindung")
    c, meta = integ["config"], dev.get("meta") or {}
    vmid, node = meta.get("vmid") or dev["ext_id"][6:], meta.get("node")
    if not node:
        raise HTTPException(409, "Der Proxmox-Knoten dieses Gasts ist unbekannt – bitte die Anbindung abgleichen.")
    name = "homeatlas-" + time.strftime("%Y%m%d-%H%M", time.localtime())
    kind = "lxc" if dev.get("type") == "lxc" else "qemu"
    path = f"/nodes/{urllib.parse.quote(str(node), safe='')}/{kind}/{urllib.parse.quote(str(vmid), safe='')}/snapshot"
    if post is None:
        scheme, host, port = connectors.endpoint(c, 8006)
        hdr = {"Authorization": f"PVEAPIToken={c['token_id']}={c['token_secret']}", "Content-Type": "application/x-www-form-urlencoded"}

        def post(p, body):
            req = urllib.request.Request(f"{scheme}://{host}:{port}/api2/json{p}", data=urllib.parse.urlencode(body).encode(), method="POST", headers=hdr)
            try:
                with connectors._OPENER.open(req, timeout=30) as r:
                    return r.status, r.read().decode(errors="replace")
            except urllib.error.HTTPError as e:
                return e.code, (e.reason or "") + " " + e.read().decode(errors="replace")
    status, body = post(path, {"snapname": name, "description": "Vor dem Update durch HomeAtlas"})
    if status == 200:
        return name
    if status in (401, 403):
        raise HTTPException(502, "Proxmox lehnt den Snapshot ab: Dem Token fehlt das Recht VM.Snapshot auf diesem Gast.")
    raise HTTPException(502, f"Proxmox legt keinen Snapshot an ({status}): {body.strip()[:200]}")


def create(device_id, action, reboot=None, snap=False, post=None):
    if action not in ACTIONS:
        raise HTTPException(400, "Unbekannte Aktion (update, reboot)")
    dev = db.one("SELECT * FROM devices WHERE id=?", (device_id,))
    if not dev:
        raise HTTPException(404, "Gerät nicht gefunden")
    meta = dev.get("meta") or {}
    rep = meta.get("report")
    now = db.now()
    if not rep:
        raise HTTPException(409, "Auf diesem Gerät läuft kein Melder. Updates per Klick gehen nur über den Melder.")
    if now - (rep.get("received") or 0) > reports.stale_after(rep):
        raise HTTPException(409, "Der Melder dieses Geräts meldet sich nicht mehr. Der Auftrag würde nicht abgeholt.")
    can = rep.get("can") or {}
    if not can.get(action):
        flag = "ALLOW_UPDATE=1" if action == "update" else "ALLOW_REBOOT=1"
        raise HTTPException(409, f"Auf dem Rechner nicht freigegeben. Dort in /etc/homeatlas-report.conf {flag} eintragen; "
                                 "mit der nächsten Meldung ist der Knopf nutzbar.")
    if db.one("SELECT id FROM jobs WHERE device_id=? AND status IN ('pending','sent')", (device_id,)):
        raise HTTPException(409, "Für dieses Gerät läuft schon ein Auftrag.")
    if reboot is None:
        reboot = bool(meta.get("update_reboot"))
    reboot = bool(reboot) and action == "update" and bool(can.get("reboot"))
    with audit.track("Melder", f"{ACTIONS[action]}: {dev['name']}", {"gerät": dev["name"], "aktion": action, "neustart": reboot, "snapshot": bool(snap)}):
        name = snapshot(dev, post) if snap else None
        jid = db.x("INSERT INTO jobs(device_id,action,status,created,by,reboot,snapshot,secret) VALUES(?,?,?,?,?,?,?,?)",
                   (device_id, action, "pending", now, audit.ACTOR.get() or "", int(reboot), name, secrets.token_hex(8)))
    return _row(db.one("SELECT * FROM jobs WHERE id=?", (jid,)))


def next_for(device_id, can):
    """Den wartenden Auftrag an den Melder übergeben (einmal). can: was der Melder laut eigener Meldung ausführen darf."""
    j = db.one("SELECT * FROM jobs WHERE device_id=? AND status='pending' ORDER BY id LIMIT 1", (device_id,))
    if not j or not (can or {}).get(j["action"]):
        return None
    db.x("UPDATE jobs SET status='sent', sent=? WHERE id=?", (db.now(), j["id"]))
    return {"id": j["id"], "action": j["action"], "reboot": bool(j["reboot"]), "secret": j["secret"]}


def finish(data):
    j = db.one("SELECT * FROM jobs WHERE id=?", (reports._int(data.get("id"), 1) or 0,))
    if not j or j["status"] != "sent" or not secrets.compare_digest(str(data.get("secret") or ""), j["secret"] or "-"):
        raise HTTPException(404, "Auftrag unbekannt oder schon abgeschlossen")
    rc = reports._int(data.get("rc"), 0, 255)
    rc = 1 if rc is None else rc
    out = str(data.get("output") or "")[-OUT_MAX:]
    db.x("UPDATE jobs SET status=?, finished=?, rc=?, output=? WHERE id=?", ("done" if rc == 0 else "failed", db.now(), rc, out, j["id"]))
    dev = db.one("SELECT * FROM devices WHERE id=?", (j["device_id"],))
    if dev:
        from . import monitor
        what = ACTIONS[j["action"]]
        monitor.queue((f"✅ {dev['name']}: {what} erledigt" if rc == 0 else f"🔴 {dev['name']}: {what} fehlgeschlagen (Code {rc})"),
                      monitor.area_of(dev), "up" if rc == 0 else "down")
    return {"ok": True}


def tick():
    """Aufträge, die niemand abholt oder die nie zurückmelden, nach sechs Stunden schließen."""
    cut = db.now() - STALE_S
    db.x("UPDATE jobs SET status='failed', finished=?, rc=124, output='Der Melder hat den Auftrag nicht abgeholt.' WHERE status='pending' AND created<?", (db.now(), cut))
    db.x("UPDATE jobs SET status='failed', finished=?, rc=124, output='Der Melder hat kein Ergebnis zurückgemeldet.' WHERE status='sent' AND sent<?", (db.now(), cut))
    db.x("DELETE FROM jobs WHERE created<?", (db.now() - 90 * 86400,))


@router.post("/api/jobs")
def post_job(d: dict = Body(...)):
    """{device_id, action: update|reboot, reboot?: bool, snapshot?: bool, remember?: bool}"""
    dev_id = reports._int(d.get("device_id"), 1) or 0
    if d.get("remember") and d.get("action") == "update":
        dev = db.one("SELECT * FROM devices WHERE id=?", (dev_id,))
        if dev:
            meta = dict(dev.get("meta") or {})
            meta["update_reboot"] = bool(d.get("reboot"))
            db.update("devices", dev_id, {"meta": meta})
    return create(dev_id, d.get("action"), d.get("reboot"), bool(d.get("snapshot")))


@router.get("/api/jobs")
def get_jobs(device_id: int = 0):
    rows = db.q("SELECT * FROM jobs WHERE (?=0 OR device_id=?) ORDER BY id DESC LIMIT 50", (device_id, device_id))
    return {"jobs": [_row(j, True) for j in rows]}


@router.post("/api/jobs/{jid}/cancel")
def cancel(jid: int):
    """Nur solange der Melder den Auftrag noch nicht abgeholt hat."""
    if not db.one("SELECT id FROM jobs WHERE id=? AND status='pending'", (jid,)):
        raise HTTPException(409, "Der Auftrag ist schon beim Melder und lässt sich nicht mehr zurückholen.")
    db.x("UPDATE jobs SET status='failed', finished=?, rc=125, output='Zurückgezogen.' WHERE id=?", (db.now(), jid))
    return {"ok": True}


@router.post("/api/report/job")
def post_result(data: dict = Body(...)):
    return finish(data)


# ------------------------------------------------------------ Dockhand
def _dh(integ, call=None):
    """(aufruf(methode, pfad, body) → Daten, Basisadresse)"""
    c = integ["config"]
    base = (c.get("url") or "").strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise RuntimeError("Dockhand: Die Adresse muss mit http:// oder https:// beginnen (zum Beispiel http://dockhand:3000)")
    if call is not None:
        return call
    hdr = {"Content-Type": "application/json", "Accept": "application/json"}
    if c.get("token"):
        hdr["Authorization"] = "Bearer " + c["token"]

    def call(method, path, body=None):
        req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, method=method, headers=hdr)
        try:
            with connectors._OPENER.open(req, timeout=60) as r:
                raw = r.read().decode(errors="replace")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise RuntimeError("Dockhand lehnt die Anmeldung ab – API-Token prüfen (Profil → API tokens, beginnt mit dh_)") from None
            raise RuntimeError(f"Dockhand antwortet mit {e.code}: {e.read().decode(errors='replace').strip()[:200]}") from None
        try:
            return json.loads(raw or "null")
        except ValueError:
            return raw
    return call


def _list(v, *keys):
    """Dockhand liefert Listen mal direkt, mal in einem Objekt – beides annehmen."""
    if isinstance(v, list):
        return v
    if isinstance(v, dict):
        for k in keys:
            if isinstance(v.get(k), list):
                return v[k]
    return []


def _first(d, *keys):
    return next((d[k] for k in keys if d.get(k) not in (None, "")), None)


def dockhand_pending(call):
    """[{env, cid, name, image}] aus Dockhands Liste anstehender Updates, über alle Umgebungen."""
    out = []
    for env in _list(call("GET", "/api/environments"), "environments", "items", "data"):
        eid = _first(env, "id", "environmentId") if isinstance(env, dict) else None
        if eid is None:
            continue
        for u in _list(call("GET", f"/api/containers/pending-updates?env={urllib.parse.quote(str(eid))}"), "updates", "pending", "pendingUpdates", "containers", "items", "data"):
            if not isinstance(u, dict):
                continue
            name = str(_first(u, "containerName", "name", "container") or "").lstrip("/")
            cid = _first(u, "containerId", "id")
            if name and cid:
                out.append({"env": eid, "cid": str(cid), "name": name, "image": str(_first(u, "currentImage", "image", "imageName") or "")})
    return out


def sync_dockhand(integ, call=None):
    call = _dh(integ, call)
    pend = dockhand_pending(call)
    hit = set()
    for p in pend:
        dev = db.one("SELECT * FROM devices WHERE type='container' AND lower(name)=? ORDER BY id LIMIT 1", (p["name"].lower(),))
        if not dev:
            continue
        hit.add(dev["id"])
        meta = dict(dev.get("meta") or {})
        meta["dockhand"] = {"integ": integ["id"], "env": p["env"], "cid": p["cid"]}
        db.update("devices", dev["id"], {"meta": meta})
        updates.record(dev["id"], "dockhand", [{"key": "dockhand:image", "title": "Container-Image", "installed": p["image"].rsplit("/", 1)[-1] or None,
                                                "latest": "neues Abbild", "available": True}])
    for dev in db.q("SELECT * FROM devices WHERE meta LIKE ?", ('%"dockhand"%',)):
        m = dict(dev.get("meta") or {})
        if dev["id"] in hit or (m.get("dockhand") or {}).get("integ") != integ["id"]:
            continue
        m.pop("dockhand", None)
        db.update("devices", dev["id"], {"meta": m})
        updates.record(dev["id"], "dockhand", [])
    try:                                                    # die nächste Prüfung in Dockhand anstoßen; ihr Ergebnis liest der nächste Abgleich
        for env in {p["env"] for p in pend} or {e.get("id") for e in _list(call("GET", "/api/environments"), "environments", "items", "data") if isinstance(e, dict)}:
            if env is not None:
                call("POST", f"/api/containers/check-updates?env={urllib.parse.quote(str(env))}", {})
    except Exception:  # noqa: BLE001 – die Prüfung ist ein Zusatz, der Abgleich selbst hat geklappt
        pass
    return f"{len(pend)} Container mit neuem Abbild" + (f", davon {len(pend) - len(hit)} ohne Gerät in HomeAtlas" if len(pend) > len(hit) else "") if pend else "alle Container aktuell"


def dockhand_update(device_id, call=None):
    dev = db.one("SELECT * FROM devices WHERE id=?", (device_id,))
    ref = ((dev or {}).get("meta") or {}).get("dockhand")
    if not dev or not ref:
        raise HTTPException(409, "Für diesen Container meldet Dockhand kein anstehendes Update.")
    integ = db.one("SELECT * FROM integrations WHERE id=?", (ref.get("integ") or 0,))
    if not integ or not integ.get("enabled"):
        raise HTTPException(409, "Die Dockhand-Anbindung fehlt oder ist abgeschaltet.")
    if str(integ["config"].get("control") or "").lower() not in ("1", "true", "on", "yes"):
        raise HTTPException(403, "Updates per Klick sind in der Dockhand-Anbindung nicht erlaubt (Haken „Updates auslösen erlauben“).")
    image = str((dev.get("meta") or {}).get("image") or dev.get("note") or "").lower()
    if any(s in image or s in dev["name"].lower() for s in SELF):
        raise HTTPException(409, "Dockhand und HomeAtlas aktualisiert HomeAtlas nicht selbst. Dockhand in Dockhand, HomeAtlas mit ./update.sh.")
    with audit.track("Dockhand", f"Container aktualisieren: {dev['name']}", {"gerät": dev["name"]}):
        try:
            res = _dh(integ, call)("POST", f"/api/containers/batch-update?env={urllib.parse.quote(str(ref['env']))}", {"containerIds": [ref["cid"]]})
        except RuntimeError as e:
            raise HTTPException(502, str(e)) from None
    threading.Timer(45, lambda: connectors.sync(integ["id"])).start()
    return {"ok": True, "device": dev["name"], "result": json.dumps(res, ensure_ascii=False)[:400] if not isinstance(res, str) else res[:400]}


@router.post("/api/jobs/dockhand")
def post_dockhand(d: dict = Body(...)):
    return dockhand_update(reports._int(d.get("device_id"), 1) or 0)


connectors.SYNC.update({"dockhand": sync_dockhand})
