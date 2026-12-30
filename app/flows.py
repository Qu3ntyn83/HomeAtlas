"""Verbindungen ins Internet: welcher Server und welcher Dienst spricht gerade mit wem – und mit wem bisher.

Quellen:
  OPNsense   Die Zustandstabelle der Firewall wird regelmäßig abgefragt. Sie kennt jede Verbindung, die über die Firewall läuft,
             aber nur die Adresse des Rechners, nicht den Container dahinter.
  Melder     Auf Docker-Hosts liefert der Linux-Melder, welcher Container mit welchem Ziel spricht. Damit wird eine Verbindung
             des Hosts dem Container zugeordnet. Ohne OPNsense sind die Meldungen selbst die Quelle (dann ohne Datenmenge).

Erfasst werden nur Geräte aus den Bereichen Server, Speicher und Dienste, keine Gäste, und nur Ziele im Internet.
Aufgehoben wird verdichtet: je Stunde eine Zeile je Gerät, Ziel, Port und Protokoll, ältere Stunden werden zu Tagen.
Zwischen zwei Abfragen entstandene und wieder beendete Verbindungen sieht HomeAtlas nicht.
"""
import sqlite3
import threading
import time

from fastapi import APIRouter, Body, HTTPException

from . import db, geo, types, vault

router = APIRouter()
SCOPE = {"servers", "storage", "apps"}
HOUR, DAY = 3600, 86400
HOURLY_DAYS = 8                 # so lange bleiben Stundenwerte, danach Tageswerte
MAX_STATES = 60000
RANGES = {"24h": DAY, "7d": 7 * DAY, "30d": 30 * DAY, "90d": 90 * DAY}
NEW_FOR = DAY                   # so lange gilt ein Land als „neu“ für ein Gerät
BASELINE = 2 * DAY              # erst wenn ein Gerät so lange beobachtet wird, ist etwas „neu“ – sonst wäre am Anfang alles neu
OWNER_TTL = 900

SCHEMA = """
CREATE TABLE IF NOT EXISTS flows(
  id INTEGER PRIMARY KEY, res INTEGER NOT NULL DEFAULT 0, hour INTEGER NOT NULL, device_id INTEGER NOT NULL, owner TEXT NOT NULL DEFAULT '',
  dst TEXT NOT NULL, dport INTEGER NOT NULL DEFAULT 0, proto TEXT NOT NULL DEFAULT '', cc TEXT, asn INTEGER, org TEXT,
  bytes INTEGER NOT NULL DEFAULT 0, conns INTEGER NOT NULL DEFAULT 0, first REAL, last REAL,
  UNIQUE(res, hour, device_id, owner, dst, dport, proto));
CREATE INDEX IF NOT EXISTS flows_hour ON flows(hour);
CREATE INDEX IF NOT EXISTS flows_dev ON flows(device_id, hour);
CREATE TABLE IF NOT EXISTS flow_first(device_id INTEGER NOT NULL, cc TEXT NOT NULL, ts REAL NOT NULL, PRIMARY KEY(device_id, cc));
"""

_lock = threading.Lock()
_stop = threading.Event()
_prev = {}                      # Zustands-ID → zuletzt gesehene Bytes
_owners = {}                    # (Host, Ziel, Port) → (Gerät, Name, Zeit) aus dem Melder
LIVE = {"at": 0, "conns": [], "error": "", "source": None, "home": None, "states": 0, "ok": 0, "interval": 60}


def init():
    with db.conn() as c:
        c.executescript(SCHEMA)


def enabled():
    return str(db.setting("flows_enabled") or "0") == "1"


def _num(key, default, lo, hi):
    try:
        return max(lo, min(hi, int(db.setting(key) or default)))
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------- Geräte
def scope_devices():
    """Geräte, deren Verbindungen erfasst werden: id → Gerät, dazu Adresse → id."""
    devs, ips = {}, {}
    for d in db.q("SELECT id, name, type, ip, parent_id, meta, icon FROM devices WHERE coalesce(guest,0)=0"):
        if types.area(d["type"]) not in SCOPE:
            continue
        devs[d["id"]] = d
        for ip in [d.get("ip")] + [a.get("ip") for a in (d.get("meta") or {}).get("addrs") or []]:
            if ip and not geo.public(ip):
                ips.setdefault(ip.strip(), d["id"])
    return devs, ips


# ---------------------------------------------------------------- OPNsense
def _port(v):
    try:
        return max(0, min(65535, int(v)))
    except (TypeError, ValueError):
        return 0


def parse_states(rows, ips):
    """Zustände der Firewall → {(Gerät, Ziel, Port, Protokoll): {'bytes': n, 'ids': {...}}} und die eigene WAN-Adresse.

    Jede Verbindung steht zweimal in der Tabelle: eingehend am internen Netz und ausgehend am WAN (dort mit der umgesetzten Adresse).
    Gezählt wird die eingehende Seite, an ihr steht die Adresse des Geräts. Meldet die Firewall keine Richtung, zählt jede Zeile,
    deren Quelle ein erfasstes Gerät ist."""
    out, wan = {}, None
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        src, dst, direction = str(r.get("src_addr") or ""), str(r.get("dst_addr") or ""), str(r.get("direction") or "")
        nat = str(r.get("nat_addr") or "")
        if direction == "out":
            if not wan:                                      # ausgehend am WAN: dort steht die eigene öffentliche Adresse
                wan = src if geo.public(src) else nat if geo.public(nat) else None
            continue
        dev = ips.get(src)
        if not dev or not geo.public(dst):
            continue
        b = r.get("bytes")
        try:
            size = sum(int(x) for x in b) if isinstance(b, (list, tuple)) else int(b or 0)
        except (TypeError, ValueError):
            size = 0
        key = (dev, dst, _port(r.get("dst_port")), str(r.get("proto") or "").lower()[:8])
        e = out.setdefault(key, {"bytes": {}, "age": 0})
        e["bytes"][str(r.get("id") or f"{src}:{r.get('src_port')}>{dst}:{r.get('dst_port')}")] = size
    return out, wan


def fetch_states(cli):
    """Die ganze Zustandstabelle seitenweise holen. Die Firewall filtert nicht für uns: wir brauchen viele Adressen auf einmal."""
    rows, page = [], 1
    while len(rows) < MAX_STATES:
        r = cli.call("/diagnostics/firewall/query_states", {"current": page, "rowCount": 20000, "searchPhrase": ""}, timeout=45)
        part = r.get("rows", []) if isinstance(r, dict) else (r or [])
        rows += part
        total = (r.get("total") if isinstance(r, dict) else None) or len(rows)
        if not part or len(rows) >= int(total):
            break
        page += 1
    return rows


def _integration():
    return db.one("SELECT * FROM integrations WHERE kind='opnsense' AND enabled=1 ORDER BY id LIMIT 1")


def poll(now=None, fetch=None):
    """Ein Abgleich mit der Firewall. fetch ist nur für Tests austauschbar."""
    now = now or time.time()
    integ = _integration()
    if not integ and not fetch:
        LIVE.update(source=None, error="")
        return None
    try:
        if fetch:
            rows = fetch()
        else:
            from . import connectors
            rows = fetch_states(connectors.OpnClient(integ["config"]))
    except Exception as e:  # noqa: BLE001
        from .connectors.base import explain
        LIVE.update(source="opnsense", error=explain(e, "OPNsense") if not isinstance(e, RuntimeError) else str(e))
        return None
    devs, ips = scope_devices()
    seen, wan = parse_states(rows, ips)
    with _lock:
        first_run = not LIVE["ok"]
        gap = max(1, now - LIVE["ok"]) if LIVE["ok"] else None
        ids, conns, adds = {}, [], []
        for (dev, dst, dport, proto), e in seen.items():
            delta = new = 0
            for sid, size in e["bytes"].items():
                ids[sid] = size
                if sid in _prev:
                    delta += max(0, size - _prev[sid])
                else:
                    new += 1
                    delta += 0 if first_run else size      # beim ersten Abgleich nach dem Start: alte Verbindungen nicht dieser Stunde anrechnen
            tdev, owner = _owner(dev, dst, dport, now, devs)
            g = geo.lookup(dst)
            conns.append({"device_id": tdev, "owner": owner, "dst": dst, "dport": dport, "proto": proto, "cc": g.get("cc"), "asn": g.get("asn"),
                          "org": g.get("org"), "bytes": sum(e["bytes"].values()), "rate": round(delta / gap) if gap else 0, "n": len(e["bytes"])})
            adds.append((tdev, owner, dst, dport, proto, g, delta, new))
        _prev.clear()
        _prev.update(ids)
        _add(adds, now)
        home = geo.lookup(wan).get("cc") if wan else None
        LIVE.update(at=now, ok=now, conns=conns, error="", source="opnsense", states=len(rows), home=home or LIVE.get("home"))
    return len(conns)


# ---------------------------------------------------------------- Speichern
def _add(items, now):
    """(Gerät, Name, Ziel, Port, Protokoll, Geo, Bytes, neue Verbindungen) in die laufende Stunde schreiben."""
    if not items:
        return
    hour = int(now // HOUR) * HOUR
    with db.conn() as c:
        for dev, owner, dst, dport, proto, g, size, new in items:
            c.execute("INSERT INTO flows(res,hour,device_id,owner,dst,dport,proto,cc,asn,org,bytes,conns,first,last) VALUES(0,?,?,?,?,?,?,?,?,?,?,?,?,?) "
                      "ON CONFLICT(res,hour,device_id,owner,dst,dport,proto) DO UPDATE SET bytes=bytes+excluded.bytes, conns=conns+excluded.conns, "
                      "last=excluded.last, cc=coalesce(excluded.cc,cc), asn=coalesce(excluded.asn,asn), org=coalesce(excluded.org,org)",
                      (hour, dev, owner or "", dst, dport, proto, g.get("cc"), g.get("asn"), g.get("org"), size, new, now, now))
            if g.get("cc"):
                c.execute("INSERT OR IGNORE INTO flow_first(device_id,cc,ts) VALUES(?,?,?)", (dev, g["cc"], now))


def _owner(host, dst, dport, now, devs):
    """Hat der Melder dieses Ziel einem Container des Hosts zugeordnet? → (Gerät, Name)."""
    o = _owners.get((host, dst, dport))
    if o and now - o[2] <= OWNER_TTL and (o[0] == host or o[0] in devs):
        return o[0], o[1]
    return host, ""


def _child(host, name):
    """Dokumentierter Container dieses Namens auf dem Host – dann gehört die Verbindung diesem Gerät."""
    d = db.one("SELECT id FROM devices WHERE parent_id=? AND lower(name)=lower(?) AND coalesce(guest,0)=0", (host, name))
    return d["id"] if d else None


def from_report(dev, conns, now=None):
    """Verbindungen je Container aus dem Bericht eines Melders."""
    if not conns or not enabled():
        return 0
    now = now or time.time()
    host = dev["id"]
    if types.area(dev.get("type")) not in SCOPE or dev.get("guest"):
        return 0
    direct = not (LIVE["source"] == "opnsense" and now - LIVE["ok"] < 600)     # ohne laufende Abfrage der Firewall ist der Melder die Quelle
    hour, adds, kids, n = int(now // HOUR) * HOUR, [], {}, 0
    with _lock:
        for x in conns:
            name, dst, dport, proto = x["c"], x["dst"], x["dport"], x["proto"]
            if not geo.public(dst):
                continue
            if name not in kids:
                kids[name] = _child(host, name)
            tdev, owner = (kids[name], "") if kids[name] else (host, name)
            _owners[(host, dst, dport)] = (tdev, owner, now)
            n += 1
            if direct:
                adds.append((tdev, owner, dst, dport, proto, geo.lookup(dst), x.get("bytes") or 0, 1))
            else:
                _reassign(host, tdev, owner, dst, dport, hour)
        for k in [k for k, v in _owners.items() if now - v[2] > OWNER_TTL]:
            del _owners[k]
        if direct:
            _add(adds, now)
            mine = {host, *[k for k in kids.values() if k]}
            LIVE["conns"] = [c for c in LIVE["conns"] if c["device_id"] not in mine or c.get("src") != "melder"] + [
                {"device_id": a[0], "owner": a[1], "dst": a[2], "dport": a[3], "proto": a[4], "cc": a[5].get("cc"), "asn": a[5].get("asn"),
                 "org": a[5].get("org"), "bytes": a[6], "rate": 0, "n": 1, "src": "melder", "at": now} for a in adds]
            LIVE.update(at=now, source=LIVE["source"] or "melder")
    return n


def _reassign(host, tdev, owner, dst, dport, hour):
    """Was die Firewall in dieser und der letzten Stunde dem Host zugeschrieben hat, gehört dem Container."""
    if tdev == host and not owner:
        return
    with db.conn() as c:
        rows = c.execute("SELECT * FROM flows WHERE res=0 AND hour>=? AND device_id=? AND owner='' AND dst=? AND dport=?", (hour - HOUR, host, dst, dport)).fetchall()
        for r in rows:
            try:
                c.execute("UPDATE flows SET device_id=?, owner=? WHERE id=?", (tdev, owner, r["id"]))
            except sqlite3.IntegrityError:           # der Container hat für diese Stunde schon eine Zeile: zusammenlegen
                c.execute("UPDATE flows SET bytes=bytes+?, conns=conns+?, first=min(first,?), last=max(last,?) WHERE res=0 AND hour=? AND device_id=? AND owner=? "
                          "AND dst=? AND dport=? AND proto=?", (r["bytes"], r["conns"], r["first"], r["last"], r["hour"], tdev, owner, dst, dport, r["proto"]))
                c.execute("DELETE FROM flows WHERE id=?", (r["id"],))
            if r["cc"]:
                c.execute("INSERT OR IGNORE INTO flow_first(device_id,cc,ts) VALUES(?,?,?)", (tdev, r["cc"], r["first"] or r["last"]))
    for cn in LIVE["conns"]:
        if cn["device_id"] == host and not cn["owner"] and cn["dst"] == dst and cn["dport"] == dport:
            cn["device_id"], cn["owner"] = tdev, owner


def compact(now=None):
    """Stundenwerte, die älter als HOURLY_DAYS sind, zu Tageswerten zusammenlegen; Tageswerte nach flows_days löschen."""
    now = now or time.time()
    edge = int((now - HOURLY_DAYS * DAY) // DAY) * DAY
    with db.conn() as c:
        c.execute("INSERT INTO flows(res,hour,device_id,owner,dst,dport,proto,cc,asn,org,bytes,conns,first,last) "
                  "SELECT 1, (hour/86400)*86400, device_id, owner, dst, dport, proto, max(cc), max(asn), max(org), sum(bytes), sum(conns), min(first), max(last) "
                  "FROM flows WHERE res=0 AND hour<? GROUP BY (hour/86400)*86400, device_id, owner, dst, dport, proto "
                  "ON CONFLICT(res,hour,device_id,owner,dst,dport,proto) DO UPDATE SET bytes=bytes+excluded.bytes, conns=conns+excluded.conns, "
                  "first=min(first,excluded.first), last=max(last,excluded.last)", (edge,))
        c.execute("DELETE FROM flows WHERE res=0 AND hour<?", (edge,))
        c.execute("DELETE FROM flows WHERE hour<?", (now - _num("flows_days", 90, 7, 400) * DAY,))
        c.execute("DELETE FROM flows WHERE device_id NOT IN (SELECT id FROM devices)")
        c.execute("DELETE FROM flow_first WHERE device_id NOT IN (SELECT id FROM devices)")


_t_compact = [0.0]


def tick():
    """Vom Planer: einmal je Stunde verdichten und aufräumen."""
    if time.time() - _t_compact[0] > HOUR:
        _t_compact[0] = time.time()
        compact()


def _loop():
    while not _stop.is_set():
        wait = 15
        try:
            if enabled():
                wait = _num("flows_interval", 60, 15, 900)
                LIVE["interval"] = wait
                poll()
            elif LIVE["conns"] or LIVE["source"]:
                with _lock:
                    LIVE.update(conns=[], source=None, error="", ok=0)
                    _prev.clear()
        except Exception as e:  # noqa: BLE001 – die Erfassung darf an einem Fehler nicht sterben
            print("flows:", e, flush=True)
            LIVE["error"] = str(e)
        _stop.wait(wait)


def start():
    threading.Thread(target=_loop, daemon=True, name="flows").start()


# ---------------------------------------------------------------- Abfragen
def _dest_key(r):
    """Ziele zusammenfassen: ein Betreiber hat viele Adressen (CDN). Ohne Betreiber bleibt es bei der Adresse."""
    return (r.get("asn") or r["dst"], r.get("cc") or "", r["dport"], r["proto"])


def view(rng="live", device_id=0, cc="", frm=0, to=0, now=None):
    now = now or time.time()
    devs, _ = scope_devices()
    live = rng == "live"
    if live:
        stale = now - LIVE["at"] > max(180, 3 * LIVE["interval"])
        rows = [] if stale else [dict(c, conns=c["n"], first=None, last=c.get("at") or LIVE["at"]) for c in LIVE["conns"]
                                 if c.get("src") != "melder" or now - c.get("at", 0) < OWNER_TTL]
    else:
        span = RANGES.get(rng, DAY)
        lo, hi = (frm, to) if frm and to else (now - span, now + 1)
        rows = db.q("SELECT device_id, owner, dst, dport, proto, max(cc) cc, max(asn) asn, max(org) org, sum(bytes) bytes, sum(conns) conns, min(first) first, max(last) last "
                    "FROM flows WHERE hour>=? AND hour<? GROUP BY device_id, owner, dst, dport, proto", (int(lo // HOUR) * HOUR if span <= 7 * DAY else int(lo // DAY) * DAY, hi))
    rows = [r for r in rows if r["device_id"] in devs]
    firsts, base = {}, {}
    for f in db.q("SELECT device_id, cc, ts FROM flow_first"):
        firsts[(f["device_id"], f["cc"])] = f["ts"]
        base[f["device_id"]] = min(base.get(f["device_id"], f["ts"]), f["ts"])

    def is_new(dev, c):
        ts = firsts.get((dev, c))
        return bool(ts and now - ts < NEW_FOR and ts - base.get(dev, ts) > BASELINE)

    countries = {}
    for r in rows:
        if device_id and r["device_id"] != device_id:
            continue
        c = countries.setdefault(r.get("cc") or "??", {"cc": r.get("cc") or "??", "bytes": 0, "conns": 0, "devices": set(), "new": False})
        c["bytes"] += r["bytes"] or 0
        c["conns"] += r["conns"] or 0
        c["devices"].add(r["device_id"])
        c["new"] = c["new"] or is_new(r["device_id"], r.get("cc"))
    groups = {}
    for r in rows:
        if (device_id and r["device_id"] != device_id) or (cc and (r.get("cc") or "??") != cc):
            continue
        d = devs[r["device_id"]]
        g = groups.setdefault((r["device_id"], r["owner"] or ""), {
            "device_id": d["id"], "name": d["name"], "type": d["type"], "icon": d.get("icon"), "owner": r["owner"] or "",
            "host": (devs.get(d.get("parent_id")) or {}).get("name") if d.get("parent_id") else None, "bytes": 0, "conns": 0, "rate": 0, "dests": {}})
        g["bytes"] += r["bytes"] or 0
        g["conns"] += r["conns"] or 0
        g["rate"] += r.get("rate") or 0
        e = g["dests"].setdefault(_dest_key(r), {"org": r.get("org"), "asn": r.get("asn"), "cc": r.get("cc"), "dport": r["dport"], "proto": r["proto"],
                                                "ips": set(), "bytes": 0, "conns": 0, "rate": 0, "first": None, "last": None,
                                                "new": is_new(r["device_id"], r.get("cc"))})
        e["ips"].add(r["dst"])
        e["bytes"] += r["bytes"] or 0
        e["conns"] += r["conns"] or 0
        e["rate"] += r.get("rate") or 0
        e["first"] = min(x for x in (e["first"], r.get("first")) if x) if (e["first"] or r.get("first")) else None
        e["last"] = max(e["last"] or 0, r.get("last") or 0) or None
    out = []
    for g in groups.values():
        dests = sorted(g["dests"].values(), key=lambda e: (-e["new"], -(e["rate"] if live else e["bytes"]), -e["conns"]))
        for e in dests:
            ips = sorted(e.pop("ips"))
            e["ip"], e["ip_count"] = ips[0], len(ips)
        g["countries"] = sorted({e["cc"] for e in dests if e["cc"]})
        g["new"] = any(e["new"] for e in dests)
        g["more"], g["dests"] = max(0, len(dests) - 40), dests[:40]
        out.append(g)
    out.sort(key=lambda g: (-g["new"], -(g["rate"] if live else g["bytes"]), -g["conns"], g["name"].lower()))
    return {"range": rng, "now": now, "enabled": enabled(), "status": status(now),
            "countries": sorted(({**c, "devices": len(c["devices"])} for c in countries.values()), key=lambda c: -c["bytes"] or -c["conns"]),
            "groups": out, "timeline": [] if live else timeline(rng, device_id, cc, now),
            "devices": sorted(({"id": d["id"], "name": d["name"]} for d in devs.values() if d["id"] in {r["device_id"] for r in rows}), key=lambda d: d["name"].lower())}


def timeline(rng, device_id=0, cc="", now=None):
    """Datenmenge und Verbindungen je Stunde (24 h, 7 Tage) oder je Tag – zum Zurückblättern."""
    now = now or time.time()
    span = RANGES.get(rng, DAY)
    step = HOUR if span <= DAY else 6 * HOUR if span <= 7 * DAY else DAY
    lo = int((now - span) // step) * step + step
    where, params = ["hour>=?"], [int((now - span) // DAY) * DAY if step == DAY else lo]
    if device_id:
        where.append("device_id=?")
        params.append(device_id)
    if cc:
        where.append("coalesce(cc,'??')=?")
        params.append(cc)
    buckets = {}
    for r in db.q(f"SELECT hour, sum(bytes) b, sum(conns) n FROM flows WHERE {' AND '.join(where)} GROUP BY hour", params):
        t = int(r["hour"] // step) * step
        if t < lo - (step if step == DAY else 0):
            continue
        b = buckets.setdefault(t, [0, 0])
        b[0] += r["b"] or 0
        b[1] += r["n"] or 0
    out, t = [], lo
    while t <= now:
        out.append({"t": t, "to": t + step, "bytes": buckets.get(t, [0, 0])[0], "conns": buckets.get(t, [0, 0])[1]})
        t += step
    return out


def status(now=None):
    now = now or time.time()
    g = geo.status()
    return {"source": LIVE["source"], "error": LIVE["error"], "at": LIVE["at"] or None, "states": LIVE["states"], "interval": LIVE["interval"],
            "home": LIVE.get("home") or (db.setting("flows_home") or "").upper() or "DE", "opnsense": bool(_integration()),
            "geo": {"ready": g["ready"], "error": g["error"], "running": g["running"], "fetched": g["fetched"], "credit": g["credit"]},
            "rows": db.one("SELECT count(*) n FROM flows")["n"], "since": (db.one("SELECT min(first) t FROM flows") or {}).get("t")}


# ---------------------------------------------------------------- API
@router.get("/api/flows")
def get_flows(range: str = "live", device_id: int = 0, cc: str = "", frm: float = 0, to: float = 0):  # noqa: A002
    if range != "live" and range not in RANGES:
        raise HTTPException(400, "Unbekannter Zeitraum")
    return view(range, device_id, cc.upper()[:2], frm, to)


@router.get("/api/flows/config")
def get_config():
    st, g = db.settings(), geo.status()
    return {"enabled": enabled(), "interval": _num("flows_interval", 60, 15, 900), "days": _num("flows_days", 90, 7, 400),
            "home": (st.get("flows_home") or "").upper(), "geo": g, "status": status()}


@router.post("/api/flows/config")
def post_config(data: dict = Body(...)):
    def put(k, v):
        db.x("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (k, str(v)))
    if "enabled" in data:
        put("flows_enabled", "1" if data["enabled"] in (True, 1, "1", "on", "true") else "0")
    for k, lo, hi in (("interval", 15, 900), ("days", 7, 400)):
        if data.get(k) not in (None, ""):
            try:
                put("flows_" + k, max(lo, min(hi, int(data[k]))))
            except (TypeError, ValueError):
                raise HTTPException(400, "Zahl erwartet") from None
    if "home" in data:
        put("flows_home", str(data["home"] or "").upper()[:2])
    if data.get("source") in geo.CREDIT:
        put("geo_source", data["source"])
    if "account" in data:
        put("geo_mm_account", str(data["account"] or "").strip()[:40])
    if data.get("key"):                                   # leer heißt: den gespeicherten Schlüssel behalten
        put("geo_mm_key", vault.seal(str(data["key"]).strip()[:120]))
    geo.STATUS.pop("tried", None)
    if enabled() and not data.get("no_refresh"):
        threading.Thread(target=geo.refresh, daemon=True, name="geo").start()
    return get_config()


@router.post("/api/flows/geo/refresh")
def post_geo_refresh():
    for _ in range(300):                                  # läuft schon ein Abruf (nach dem Speichern): auf ihn warten statt abzulehnen
        if not geo.STATUS["running"]:
            break
        time.sleep(0.5)
    res = geo.refresh(force=True)
    if res is None:
        raise HTTPException(502, geo.STATUS["error"] or "Abruf läuft bereits")
    return {"ok": True, "result": res, "geo": geo.status()}
