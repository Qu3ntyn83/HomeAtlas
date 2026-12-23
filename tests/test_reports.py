import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from app import db, monitor, reports

REP = {"host": "pve01", "ips": ["192.168.178.20"], "os": "Debian 12", "kernel": "6.8", "agent": "linux-1.0", "interval_h": 24,
       "updates": {"manager": "apt", "total": 3, "security": 1, "reboot": True,
                   "packages": [{"name": "openssl", "from": "3.0.1", "to": "3.0.2", "security": True}]},
       "disks": [{"mount": "/", "used_pct": 95, "size_gb": 100}, {"mount": "/data", "used_pct": 40, "size_gb": 900}],
       "failed_units": ["nginx.service"], "load": {"pct": 12}, "mem_pct": 40, "uptime_h": 100}


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for key, value in (("DATA", Path(self.tmp.name)), ("DB", Path(self.tmp.name) / "test.db")):
            p = patch.object(db, key, value)
            p.start()
            self.addCleanup(p.stop)
        db.init()
        monitor.init()
        self.dev = db.insert("devices", {"name": "Proxmox", "ip": "192.168.178.20", "type": "server"})
        self.sent = []
        p = patch.object(monitor, "queue", lambda text, area="other", event="down": self.sent.append((event, text)))
        p.start()
        self.addCleanup(p.stop)

    def test_store_and_problems(self):
        now = db.now()
        r = reports.store(reports.normalize({**REP, "now": now - 500}, now))
        self.assertTrue(r["matched"])
        meta = db.one("SELECT meta, os FROM devices WHERE id=?", (self.dev,))
        self.assertEqual(meta["os"], "Debian 12")
        keys = [k for k, _, _ in reports.problems(meta["meta"]["report"], now)]
        self.assertEqual(keys, ["security", "reboot", "disk:/", "units", "skew"])
        self.assertEqual(len(self.sent), 4)                        # Sicherheit, Neustart, Platte, Dienste – die Uhr nur als Hinweis
        reports.store(reports.normalize(REP, now))                 # derselbe Stand: keine zweite Meldung
        self.assertEqual(len(self.sent), 4)
        self.assertNotIn("packages", meta["meta"]["report"])       # die Paketliste bleibt aus dem Gerätestand heraus
        self.assertEqual(db.one("SELECT count(*) c FROM reports")["c"], 1)

    def test_stale_and_recovery(self):
        now = db.now()
        reports.store(reports.normalize({"host": "pve01", "ips": ["192.168.178.20"], "updates": {"total": 0}}, now))
        self.assertEqual(self.sent, [])
        with patch.object(db, "now", lambda: now + 50 * 3600):
            reports.tick()
            reports.tick()
        self.assertEqual([e for e, _ in self.sent], ["down"])
        self.assertIn("meldet sich nicht mehr", self.sent[0][1])
        reports.store(reports.normalize({"host": "pve01", "ips": ["192.168.178.20"], "updates": {"total": 0}}, db.now()))
        self.assertEqual([e for e, _ in self.sent], ["down", "up"])

    def test_unmatched_then_assign(self):
        r = reports.store(reports.normalize({"host": "fremd", "ips": ["10.9.9.9"]}, db.now()))
        self.assertFalse(r["matched"])
        rid = db.one("SELECT id FROM reports WHERE device_id IS NULL")["id"]
        other = db.insert("devices", {"name": "NAS", "type": "nas"})
        self.assertTrue(reports.assign(rid, {"device_id": other})["matched"])
        self.assertEqual(db.one("SELECT hostname FROM devices WHERE id=?", (other,))["hostname"], "fremd")
        self.assertTrue(reports.store(reports.normalize({"host": "fremd"}, db.now()))["matched"])   # danach über den Hostnamen
        self.assertEqual(db.one("SELECT count(*) c FROM reports")["c"], 1)

    def test_normalize_limits(self):
        with self.assertRaises(HTTPException):
            reports.normalize({"ips": []}, 0)
        n = reports.normalize({"host": "x" * 500, "disks": [{"mount": "/", "used_pct": 500}], "extra": {"a": 1},
                               "updates": {"packages": [{"name": "p"}] * 999}}, 0)
        self.assertEqual(len(n["host"]), 80)
        self.assertEqual(n["disks"][0]["used_pct"], 100)
        self.assertEqual(len(n["updates"]["packages"]), reports.MAX_PKGS)
        self.assertNotIn("extra", n)

    def test_delete_device_drops_report(self):
        reports.store(reports.normalize(REP, db.now()))
        db.delete_device(self.dev)
        self.assertEqual(db.one("SELECT count(*) c FROM reports")["c"], 0)


    def test_minute_interval_and_stale(self):
        """Melder im Minutentakt: stumm nach zwei ausgelassenen Meldungen plus zehn Minuten, nicht erst nach Tagen."""
        now = int(db.now())
        rep = reports.normalize({**REP, "interval_h": None, "interval_min": 5, "now": now,
                                 "updates": {**REP["updates"], "checked": now - 7200}}, now)
        self.assertEqual((rep["interval_min"], rep["updates"]["checked"]), (5, now - 7200))
        reports.store(rep)
        r = db.one("SELECT meta FROM devices WHERE id=?", (self.dev,))["meta"]["report"]
        self.assertEqual((r["interval_min"], r["updates_checked"]), (5, now - 7200))
        self.assertEqual(reports.stale_after(r), 1200)
        self.assertNotIn("stale", [k for k, _, _ in reports.problems(r, now + 1100)])
        self.assertEqual([k for k, _, _ in reports.problems(r, now + 1300)], ["stale"])
        old = reports.normalize({**REP, "now": now}, now)                      # älterer Melder: nur Stunden
        self.assertEqual((old["interval_min"], reports.stale_after(reports.summary(old, now))), (1440, 49 * 3600))


    def test_hardware_health_and_inventory(self):
        now = int(db.now())
        health = {"smart": [{"dev": "sda", "model": "WD Red", "ok": True, "temp": 33, "realloc": 8, "pending": 0},
                            {"dev": "nvme0n1", "model": "980 PRO", "ok": False, "temp": 66, "wear": 93, "media": 2},
                            {"dev": "sdb", "ok": True, "temp": 30, "realloc": 0}],
                  "pools": [{"name": "tank", "kind": "zfs", "state": "degraded"}, {"name": "rpool", "kind": "zfs", "state": "ONLINE"},
                            {"name": "md0", "kind": "raid1", "state": "DEGRADED"}], "temp": 82}
        hw = {"vendor": "Supermicro", "model": "X11SCL-F", "serial": "S123", "cpu": "Xeon E-2236", "cores": 12, "ram_mb": 64000,
              "disks": [{"name": "sda", "size_gb": 4000, "rota": True, "model": "WD Red", "serial": "W1"}], "nics": [{"name": "eno1", "mac": "AA:BB:CC:00:11:22", "speed": 1000}]}
        rep = reports.normalize({**REP, "updates": {"total": 0}, "disks": [], "failed_units": [], "now": now, "health": health, "hw": hw}, now)
        reports.store(rep)
        d = db.one("SELECT * FROM devices WHERE id=?", (self.dev,))
        got = {k: lvl for k, lvl, _ in reports.problems(d["meta"]["report"], now)}
        self.assertEqual(got, {"smartwarn:sda": "warn", "smart:nvme0n1": "bad", "wear:nvme0n1": "warn", "dtemp:nvme0n1": "bad",
                               "pool:tank": "bad", "pool:md0": "bad", "temp": "warn"})
        self.assertEqual((d["model"], d["meta"]["inventory"]["cpu"], d["meta"]["inventory"]["nics"][0]["mac"]), ("Supermicro X11SCL-F", "Xeon E-2236", "aa:bb:cc:00:11:22"))
        self.assertTrue(any("SMART-Fehler" in t for _, t in self.sent))               # ein Plattenfehler geht sofort raus
        old = reports.normalize({**REP, "now": now}, now)                            # Melder ohne Hardware-Teil: nichts kaputt
        self.assertEqual((old["health"], old["hw"]), ({"smart": [], "pools": [], "temp": None}, None))


    def test_thresholds_global_and_per_device(self):
        now = int(db.now())
        reports.store(reports.normalize({**REP, "updates": {"total": 0}, "failed_units": [], "mem_pct": 91, "now": now,
                                         "disks": [{"mount": "/", "used_pct": 88, "size_gb": 100}]}, now))
        keys = lambda: {k: lvl for k, lvl, _ in reports.problems(*(lambda m: (m["report"], now, reports.thresholds(m)))(db.one("SELECT meta FROM devices WHERE id=?", (self.dev,))["meta"]))}  # noqa: E731
        self.assertEqual(keys(), {"disk:/": "warn"})                       # ab Werk: 85 Hinweis, Speicher ungeprüft
        db.x("INSERT OR REPLACE INTO settings(key,value) VALUES('th_mem_warn','90')")
        db.x("INSERT OR REPLACE INTO settings(key,value) VALUES('th_disk_warn','90')")
        self.assertEqual(keys(), {"mem": "warn"})
        r = reports.put_thresholds(self.dev, {"disk_warn": 80, "disk_bad": 85, "mem_warn": 0, "temp_warn": ""})
        self.assertEqual((r["thresholds"]["disk_bad"], r["thresholds"]["mem_warn"], r["thresholds"]["temp_warn"]), (85, 0, 80))
        self.assertEqual(keys(), {"disk:/": "bad"})                        # Gerät strenger bei der Platte, Speicher für dieses Gerät aus
        self.assertTrue(any("88 % voll" in t for _, t in self.sent))       # die neue Schwelle löst die Nachricht sofort aus
        reports.put_thresholds(self.dev, {})
        self.assertNotIn("thresholds", db.one("SELECT meta FROM devices WHERE id=?", (self.dev,))["meta"])


if __name__ == "__main__":
    unittest.main()
