import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import alarm, audit, db, devlist, jobs, lagebild, monitor, reports


class LagebildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for key, value in (("DATA", Path(self.tmp.name)), ("DB", Path(self.tmp.name) / "test.db")):
            p = patch.object(db, key, value)
            p.start()
            self.addCleanup(p.stop)
        db.init()
        monitor.init()
        audit.init()
        p = patch.object(monitor, "queue", lambda *a, **k: None)
        p.start()
        self.addCleanup(p.stop)
        self.host = db.insert("devices", {"name": "Host", "ip": "192.168.1.20", "type": "server", "status": "online"})
        self.vm = db.insert("devices", {"name": "Immich", "ip": "192.168.1.21", "type": "vm", "parent_id": self.host, "status": "online"})
        self.pc = db.insert("devices", {"name": "PC", "ip": "192.168.1.50", "type": "pc"})

    def rep(self, dev, ip, **extra):
        now = int(db.now())
        reports.store(reports.normalize({"host": dev, "ips": [ip], "interval_h": 24, "now": now, "updates": {"total": 0}, **extra}, now))

    def test_empty_when_all_is_well(self):
        o = lagebild.build()
        self.assertEqual((o["urgent"], o["soon"], o["devices"], o["running"], o["maint"]), ([], [], 3, [], []))

    def test_urgent_soon_grouping_and_what_stays_out(self):
        self.rep("host", "192.168.1.20", updates={"total": 4, "security": 2, "reboot": True, "manager": "apt"},
                 disks=[{"mount": "/", "used_pct": 88, "size_gb": 100}], health={"pools": [{"name": "tank", "kind": "zfs", "state": "DEGRADED"}]})
        self.rep("pc", "192.168.1.50", updates={"total": 1, "security": 1, "manager": "apt"}, can={"update": True})
        db.x("INSERT INTO checks(device_id,name,kind,target,status,enabled,ever_up,since,last_error) VALUES(?,?,?,?,?,1,1,?,?)",
             (self.vm, "HTTP", "http", "http://x", "down", db.now() - 700, "Zeitüberschreitung"))
        db.x("INSERT INTO discoveries(ip,last_seen,first_seen,state) VALUES('192.168.1.99',?,?,'pending')", (db.now(), db.now()))
        o = lagebild.build()
        self.assertEqual([x["kind"] for x in o["urgent"]], ["check", "problem"])
        self.assertEqual((o["urgent"][0]["title"], o["urgent"][0]["detail"]), ("Immich · HTTP ausgefallen", "Zeitüberschreitung · läuft auf Host, der Host ist erreichbar"))
        self.assertIn("tank", o["urgent"][1]["title"])
        self.assertEqual(o["urgent"][1]["ack_key"], "pool:tank")
        titles = [x["title"] for x in o["soon"]]
        self.assertEqual(titles[0], "2 Rechner mit Sicherheitsupdates")           # gleichartige zusammengefasst, Wichtigstes zuerst
        self.assertIn("1 Rechner wartet auf einen Neustart", titles)
        self.assertIn("1 neuer Fund im Netz", titles)
        self.assertTrue(any("88 % voll" in t for t in titles))
        self.assertFalse(any("offenen Updates" in t for t in titles))             # steht schon unter Sicherheitsupdates
        self.assertEqual(o["affected"], 2)
        # quittiert, in Wartung, Gast: nichts davon steht mehr in den Listen
        monitor.ack(db.one("SELECT id FROM checks")["id"], {})
        alarm.set_ack(self.host, {"key": "pool:tank"})
        self.assertEqual(lagebild.build()["urgent"], [])
        alarm.set_maintenance(self.pc, {"hours": 1})
        devlist.set_guest([self.vm], True)
        o = lagebild.build()
        self.assertEqual(o["soon"][0]["title"], "1 Rechner mit Sicherheitsupdates")
        self.assertEqual(([m["device"] for m in o["maint"]], o["devices"]), (["PC"], 2))
        jobs.create(self.pc, "update")
        self.assertEqual([(j["device"], j["action"], j["status"]) for j in lagebild.build()["running"]], [("PC", "update", "pending")])

    def test_forecast_needs_history_and_a_rising_trend(self):
        now = 1_800_000_000
        self.assertIsNone(lagebild.forecast(self.host, "disk:/", 100, now))        # kein Verlauf
        with db.conn() as c:
            c.executemany("INSERT INTO metrics(device_id,key,ts,res,v,vmax) VALUES(?,?,?,0,?,?)",
                          [(self.host, "disk:/", now - (6 - d) * 86400, 80 + d, 80 + d) for d in range(7)] +     # ein Punkt je Tag: 80 → 86
                          [(self.pc, "disk:/", now - (6 - d) * 86400, 70, 70) for d in range(7)])                # steht still
        self.assertEqual(lagebild.forecast(self.host, "disk:/", 100, now), 14)
        self.assertEqual(lagebild.forecast(self.host, "disk:/", 92, now), 6)
        self.assertIsNone(lagebild.forecast(self.pc, "disk:/", 100, now))
        self.assertEqual((lagebild._days(1), lagebild._days(9), lagebild._days(30)), ("morgen", "in etwa 9 Tagen", "in etwa 4 Wochen"))
