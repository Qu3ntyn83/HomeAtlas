"""Schmaler Syslog-Empfang für Geräte ohne Melder (Switches, Access Points, Firewall, NAS, USV).

Kein Log-Archiv: HomeAtlas nimmt Syslog per UDP an, verwirft alles unterhalb einer einstellbaren Stufe (ab Werk: nur
Warnungen und Schlimmeres), ordnet die Zeile über die Absender-Adresse einem Gerät zu und hebt sie wenige Tage auf.
Kritische Meldungen und selbst gewählte Muster gehen als Nachricht raus. Ab Werk ist der Empfang aus.
"""
import re
import socket
import threading
import time

from fastapi import APIRouter

from . import db

router = APIRouter()
SEV = ["Notfall", "Alarm", "Kritisch", "Fehler", "Warnung", "Hinweis", "Info", "Debug"]
MAX_ROWS = 50_000
PER_MIN = 30                     # je Absender und Minute höchstens so viele Zeilen aufheben
ALERT_QUIET = 600                # dasselbe Muster vom selben Absender meldet frühestens nach zehn Minuten wieder
STATUS = {"running": False, "port": None, "error": "", "received": 0, "kept": 0, "dropped": 0, "last": None}
_PRI = re.compile(r"^<(\d{1,3})>")
_R5424 = re.compile(r"^1 (\S+) (\S+) (\S+) (\S+) (\S+) (?:-|\[.*?\])\s?(.*)$", re.S)
_R3164 = re.compile(r"^(?:[A-Z][a-z]{2}\s+\d{1,2} \d\d:\d\d:\d\d\s+|\d{4}-\d\d-\d\dT\S+\s+)?(?:(\S+)\s+)?([\w./-]+?)(?:\[\d+\])?:\s?(.*)$", re.S)
_buf, _lock = [], threading.Lock()
_stop = threading.Event()         # nur für Tests: beendet die Empfangsschleife
_rate, _told = {}, {}


def parse(raw):
    """Rohzeile → {sev, app, msg}. sev ist die Stufe 0 (Notfall) bis 7 (Debug); ohne Angabe 6."""
    text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
    text = text.strip("\x00\r\n ")
    sev = 6
    m = _PRI.match(text)
    if m:
        sev = int(m.group(1)) & 7
        text = text[m.end():]
    app, msg = "", text
    m = _R5424.match(text)
    if m:
        app, msg = ("" if m.group(3) == "-" else m.group(3)), m.group(6)
    else:
        m = _R3164.match(text)
        if m:
            app, msg = m.group(2), m.group(3)
    msg = "".join(ch if ch >= " " or ch == "\t" else " " for ch in msg).strip()
    return {"sev": sev, "app": app[:60], "msg": msg[:1000]}


def _cfg():
    st = db.settings()

    def num(k, d, lo, hi):
        try:
            return max(lo, min(hi, int(st.get(k) or d)))
        except ValueError:
            return d
    pats = []
    for ln in (st.get("syslog_patterns") or "").splitlines():
        name, _, rx = ln.partition("|")
        if name.strip() and rx.strip() and not name.lstrip().startswith("#"):
            try:
                pats.append((name.strip()[:60], re.compile(rx.strip(), re.I)))
            except re.error:
                pass
    return {"on": st.get("syslog_enabled") == "1", "port": num("syslog_port", 514, 1, 65535), "min": num("syslog_min_sev", 4, 0, 7),
            "alert": num("syslog_alert_sev", 2, -1, 7), "days": num("syslog_days", 7, 1, 90), "patterns": pats}


def _devices():
    out = {}
    for d in db.q("SELECT id, name, type, ip, parent_id, meta, guest FROM devices"):
        for ip in [d.get("ip")] + [a.get("ip") for a in ((d.get("meta") or {}).get("addrs") or []) if isinstance(a, dict)]:
            if ip:
                out.setdefault(ip, d)
    return out


def handle(raw, ip, cfg, devs, now=None):
    """Eine empfangene Zeile verarbeiten. Gibt 'kept', 'dropped' (Stufe oder Mengengrenze) zurück."""
    now = now or time.time()
    STATUS["received"] += 1
    STATUS["last"] = now
    rec = parse(raw)
    hit = next((n for n, rx in cfg["patterns"] if rx.search(rec["msg"]) or rx.search(rec["app"])), None)
    if rec["sev"] > cfg["min"] and not hit:
        STATUS["dropped"] += 1
        return "dropped"
    minute = int(now // 60)
    key = (ip, minute)
    _rate[key] = _rate.get(key, 0) + 1
    if len(_rate) > 2000:
        for k in [k for k in _rate if k[1] < minute]:
            del _rate[k]
    if _rate[key] > PER_MIN:
        STATUS["dropped"] += 1
        return "dropped"
    dev = devs.get(ip)
    with _lock:
        _buf.append((now, ip, dev["id"] if dev else None, rec["sev"], rec["app"], rec["msg"]))
    STATUS["kept"] += 1
    if hit or rec["sev"] <= cfg["alert"]:
        what = hit or SEV[rec["sev"]]
        tk = (ip, what)
        if now - _told.get(tk, 0) >= ALERT_QUIET:
            from . import alarm, monitor
            if not (dev and alarm.in_maintenance(dev, now)):
                _told[tk] = now
                monitor.queue(f"📟 {dev['name'] if dev else ip}: {what} – {(rec['app'] + ': ' if rec['app'] else '') + rec['msg'][:200]}",
                              monitor.area_of(dev) if dev else "network", "down")
    return "kept"


def flush():
    with _lock:
        rows = _buf[:]
        _buf.clear()
    if rows:
        with db.conn() as c:
            c.executemany("INSERT INTO syslog(ts,ip,device_id,sev,app,msg) VALUES(?,?,?,?,?,?)", rows)
    return len(rows)


def prune(days):
    db.x("DELETE FROM syslog WHERE ts<?", (time.time() - days * 86400,))
    n = db.one("SELECT count(*) n FROM syslog")["n"]
    if n > MAX_ROWS:
        db.x("DELETE FROM syslog WHERE id IN (SELECT id FROM syslog ORDER BY id LIMIT ?)", (n - MAX_ROWS,))


def _loop():
    sock, port, cfg, devs, t_cfg, t_prune = None, None, None, {}, 0, 0
    while not _stop.is_set():
        try:
            now = time.time()
            if now - t_cfg > 20:
                cfg, devs, t_cfg = _cfg(), _devices(), now
                if sock and (not cfg["on"] or cfg["port"] != port):
                    sock.close()
                    sock = None
                    STATUS.update(running=False, port=None)
                if cfg["on"] and not sock:
                    try:
                        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                        s.bind(("0.0.0.0", cfg["port"]))
                        s.settimeout(2)
                        sock, port = s, cfg["port"]
                        STATUS.update(running=True, port=port, error="")
                    except OSError as e:
                        STATUS.update(running=False, port=None, error=f"UDP-Port {cfg['port']} lässt sich nicht öffnen: {e.strerror or e}")
                if not cfg["on"]:
                    STATUS["error"] = ""
            if not sock:
                time.sleep(5)
                continue
            try:
                raw, addr = sock.recvfrom(8192)
                handle(raw, addr[0], cfg, devs)
            except socket.timeout:
                pass
            if _buf and (len(_buf) >= 200 or now - STATUS.get("_flushed", 0) > 2):
                STATUS["_flushed"] = now
                flush()
            if now - t_prune > 3600:
                t_prune = now
                prune(cfg["days"])
        except Exception as e:  # noqa: BLE001 – der Empfang darf an einer kaputten Zeile nicht sterben
            print("syslog:", e, flush=True)
            time.sleep(2)
    if sock:
        sock.close()
    STATUS.update(running=False, port=None)


def start():
    threading.Thread(target=_loop, daemon=True, name="syslog").start()


@router.get("/api/syslog")
def get_syslog(device_id: int = 0, q: str = "", sev: int = 7, limit: int = 200):
    where, params = ["s.sev<=?"], [max(0, min(7, sev))]
    if device_id:
        where.append("s.device_id=?")
        params.append(device_id)
    if q.strip():
        where.append("(s.msg LIKE ? OR s.app LIKE ? OR s.ip LIKE ?)")
        params += [f"%{q.strip()}%"] * 3
    rows = db.q("SELECT s.id, s.ts, s.ip, s.device_id, s.sev, s.app, s.msg, d.name AS device FROM syslog s LEFT JOIN devices d ON d.id=s.device_id "
                f"WHERE {' AND '.join(where)} ORDER BY s.id DESC LIMIT ?", (*params, max(1, min(1000, limit))))
    return {"rows": rows, "status": {k: v for k, v in STATUS.items() if not k.startswith("_")}, "levels": SEV,
            "total": db.one("SELECT count(*) n FROM syslog")["n"]}
