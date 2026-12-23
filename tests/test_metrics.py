import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import db, metrics, monitor, reports


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for key, value in (("DATA", Path(self.tmp.name)), ("DB", Path(self.tmp.name) / "test.db")):
            p = patch.object(db, key, value)
            p.start()
            self.addCleanup(p.stop)
        db.init()
        monitor.init()
        self.dev = db.insert("devices", {"name": "Host", "ip": "192.168.1.20", "type": "server"})
        p = patch.object(monitor, "queue", lambda *a, **k: None)
        p.start()
        self.addCleanup(p.stop)

    def test_report_writes_values(self):
        now = int(db.now())
        rep = reports.normalize({"host": "host", "ips": ["192.168.1.20"], "load": {"pct": 12}, "mem_pct": 40, "now": now,
                                 "disks": [{"mount": "/", "used_pct": 71, "size_gb": 100}],
                                 "health": {"temp": 48, "smart": [{"dev": "sda", "ok": True, "temp": 33}]}}, now)
        reports.store(rep)
        got = {r["key"]: r["v"] for r in db.q("SELECT key, v FROM metrics WHERE device_id=?", (self.dev,))}
        self.assertEqual(got, {"load": 12, "mem": 40, "disk:/": 71, "temp": 48, "dtemp:sda": 33})
        self.assertEqual(metrics.get_metrics(self.dev, "24h")["series"]["disk:/"][0][1:], [71, 71])

    def test_compact_keeps_average_and_peak(self):
        now = 1_800_000_000
        with db.conn() as c:                                   # vor fünf Tagen: eine Stunde mit Werten 10 und 30
            base = (now - 5 * 86400) // 3600 * 3600
            c.executemany("INSERT INTO metrics(device_id,key,ts,res,v,vmax) VALUES(?,?,?,?,?,?)",
                          [(self.dev, "load", base + 60, 0, 10, 10), (self.dev, "load", base + 1800, 0, 30, 30),
                           (self.dev, "load", now - 600, 0, 50, 50), (999, "load", now - 600, 0, 1, 1)])
        metrics.compact(now)
        rows = db.q("SELECT ts, res, v, vmax FROM metrics ORDER BY ts")
        self.assertEqual([(r["ts"], r["res"], r["v"], r["vmax"]) for r in rows], [(base, 1, 20, 30), (now - 600, 0, 50, 50)])   # fremdes Gerät ist weg
        metrics.compact(now + 40 * 86400)                       # später: aus der Stunde wird ein Tag, der Höchstwert bleibt
        old = db.q("SELECT res, v, vmax FROM metrics WHERE res=2 ORDER BY ts")
        self.assertEqual([(r["res"], r["v"], r["vmax"]) for r in old], [(2, 20, 30), (2, 50, 50)])
        metrics.compact(now + 500 * 86400)
        self.assertEqual(db.q("SELECT * FROM metrics"), [])

    def test_series_is_thinned(self):
        now = 1_800_000_000
        with db.conn() as c:
            c.executemany("INSERT INTO metrics(device_id,key,ts,res,v,vmax) VALUES(?,?,?,?,?,?)",
                          [(self.dev, "mem", now - i * 300, 0, i % 50, i % 50) for i in range(2000)])
        s = metrics.series(self.dev, 7 * 86400, now)["mem"]
        self.assertLessEqual(len(s), metrics.POINTS + 2)
        self.assertTrue(all(p[2] >= p[1] for p in s))
        db.delete_device(self.dev)
        self.assertEqual(db.q("SELECT * FROM metrics"), [])
