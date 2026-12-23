"""Verlauf: wenige Kennzahlen je Gerät über die Zeit (Last, Speicher, Platten, Temperaturen).

Die Werte kommen aus den Meldungen der Melder. Damit die Datenbank klein bleibt, wird nach Alter verdichtet:
Einzelwerte 48 Stunden, Stundenwerte 30 Tage, Tageswerte 400 Tage. Verdichtete Zeilen tragen Mittelwert und Höchstwert.
"""
from fastapi import APIRouter, HTTPException

from . import db

router = APIRouter()
RAW_S, HOUR_S, DAY_S = 48 * 3600, 30 * 86400, 400 * 86400
MAX_KEYS = 60
RANGES = {"24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400, "1y": 365 * 86400}
POINTS = 240
_last_compact = 0


def values(rep):
    """{schlüssel: wert} aus einem Bericht."""
    out = {}
    if rep.get("load") is not None:
        out["load"] = rep["load"]
    if rep.get("mem_pct") is not None:
        out["mem"] = rep["mem_pct"]
    for d in rep.get("disks") or []:
        out["disk:" + d["mount"]] = d["used_pct"]
    h = rep.get("health") or {}
    if h.get("temp") is not None:
        out["temp"] = h["temp"]
    for x in h.get("smart") or []:
        if x.get("temp") is not None:
            out["dtemp:" + x["dev"]] = x["temp"]
    return dict(list(out.items())[:MAX_KEYS])


def record(device_id, rep, now):
    rows = [(device_id, k, int(now), 0, float(v), float(v)) for k, v in values(rep).items()]
    if rows:
        with db.conn() as c:
            c.executemany("INSERT INTO metrics(device_id,key,ts,res,v,vmax) VALUES(?,?,?,?,?,?)", rows)


def compact(now=None):
    """Alte Einzelwerte zu Stundenwerten, alte Stundenwerte zu Tageswerten. Grenzen liegen auf vollen Stunden und Tagen."""
    now = int(now or db.now())
    with db.conn() as c:
        for res, keep, step in ((0, RAW_S, 3600), (1, HOUR_S, 86400)):
            cut = (now - keep) // step * step
            c.execute("INSERT INTO metrics(device_id,key,ts,res,v,vmax) SELECT device_id, key, (ts/?)*?, ?, avg(v), max(vmax) FROM metrics "
                      "WHERE res=? AND ts<? GROUP BY device_id, key, ts/?", (step, step, res + 1, res, cut, step))
            c.execute("DELETE FROM metrics WHERE res=? AND ts<?", (res, cut))
        c.execute("DELETE FROM metrics WHERE ts<?", (now - DAY_S,))
        c.execute("DELETE FROM metrics WHERE device_id NOT IN (SELECT id FROM devices)")


def tick():
    global _last_compact
    now = db.now()
    if now - _last_compact >= 3600:
        _last_compact = now
        compact(now)


def series(device_id, span, now=None):
    """{schlüssel: [[zeit, mittel, höchstwert], …]} für den Zeitraum, auf höchstens POINTS Punkte je Reihe verdichtet."""
    now = int(now or db.now())
    bucket = max(60, span // POINTS)
    out = {}
    for r in db.q("SELECT key, (ts/?)*? AS t, avg(v) AS v, max(vmax) AS m FROM metrics WHERE device_id=? AND ts>=? GROUP BY key, ts/? ORDER BY key, t",
                  (bucket, bucket, device_id, now - span, bucket)):
        out.setdefault(r["key"], []).append([r["t"], round(r["v"], 1), round(r["m"], 1)])
    return out


@router.get("/api/metrics/{device_id}")
def get_metrics(device_id: int, range: str = "24h"):  # noqa: A002 – der Name gehört zur Adresse
    if range not in RANGES:
        raise HTTPException(400, "range: 24h, 7d, 30d oder 1y")
    now = int(db.now())
    return {"range": range, "from": now - RANGES[range], "to": now, "series": series(device_id, RANGES[range], now)}
