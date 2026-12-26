import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from app import audit, db, devlist, monitor, reports


class DevlistTests(unittest.TestCase):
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
        self.host = db.insert("devices", {"name": "Host", "ip": "192.168.1.20", "type": "server"})
        self.vm = db.insert("devices", {"name": "VM", "ip": "192.168.1.21", "type": "vm", "parent_id": self.host})
        self.sw = db.insert("devices", {"name": "Switch", "ip": "192.168.1.2", "type": "switch", "status": "offline"})

    def row(self, did):
        return next(r for r in devlist.overview()["rows"] if r["id"] == did)

    def test_tags_are_cleaned(self):
        self.assertEqual(devlist.clean_tags(" Prod, #backup ;prod,  zwei   Wörter ,, "), ["backup", "Prod", "zwei Wörter"])
        self.assertEqual(len(devlist.clean_tags([f"t{i}" for i in range(50)])), devlist.TAGS_PER_DEV)

    def test_overview_combines_checks_reports_and_maintenance(self):
        now = int(db.now())
        reports.store(reports.normalize({"host": "host", "ips": ["192.168.1.20"], "interval_h": 24, "now": now,
                                         "updates": {"total": 7, "security": 2, "reboot": True, "manager": "apt"},
                                         "disks": [{"mount": "/", "used_pct": 95, "size_gb": 100}]}, now))
        db.x("INSERT INTO checks(device_id,name,kind,target,status,enabled) VALUES(?,?,?,?,?,1)", (self.vm, "HTTP", "http", "http://x", "down"))
        db.x("INSERT INTO checks(device_id,name,kind,target,status,enabled) VALUES(?,?,?,?,?,1)", (self.vm, "Ping", "ping", "x", "up"))
        h, v, s = self.row(self.host), self.row(self.vm), self.row(self.sw)
        self.assertEqual((h["level"], h["updates"], h["security"], h["reboot"], h["patch"]), ("bad", 7, 2, True, True))
        self.assertTrue(any("95 % voll" in p["text"] for p in h["problems"]))
        self.assertEqual((v["level"], v["checks"], v["down"], v["patch"]), ("bad", 2, ["HTTP"], False))
        self.assertEqual((s["level"], s["checks"], s["unreachable"]), ("warn", 0, True))   # ohne Check und Melder, aber nicht erreichbar
        self.assertFalse(h["unreachable"])
        devlist.bulk({"ids": [self.host], "maint_hours": 2})
        self.assertTrue(self.row(self.host)["maint"] and self.row(self.vm)["maint"])  # die VM erbt die Wartung
        from app import alarm
        for key in [p["key"] for p in reports.patchstate()["rows"][0]["problems"]]:
            alarm.set_ack(self.host, {"key": key})
        self.assertEqual((self.row(self.host)["level"], self.row(self.host)["problems"]), ("ok", []))   # quittiert zählt nicht

    def test_bulk_edit_tags_area_type_room(self):
        r = devlist.bulk({"ids": [self.host, self.vm, 9999], "tags_add": "Prod, Backup", "room": " Keller ", "area_own": "Medien"})
        self.assertEqual(r["changed"], 2)
        d = db.one("SELECT * FROM devices WHERE id=?", (self.vm,))
        self.assertEqual((d["room"], d["meta"]["tags"], d["meta"]["area_own"], d["parent_id"]), ("Keller", ["Backup", "Prod"], "Medien", self.host))
        devlist.bulk({"ids": [self.vm], "tags_remove": ["prod"], "tags_add": ["neu"], "type": "nas", "area_own": "", "room": ""})
        d = db.one("SELECT * FROM devices WHERE id=?", (self.vm,))
        self.assertEqual((d["type"], d["room"], d["meta"]["tags"], "area_own" in d["meta"]), ("nas", None, ["Backup", "neu"], False))
        devlist.bulk({"ids": [self.vm], "tags": []})
        self.assertNotIn("tags", db.one("SELECT meta FROM devices WHERE id=?", (self.vm,))["meta"])
        o = devlist.overview()
        self.assertEqual(([t["name"] for t in o["tags"]], [t["count"] for t in o["tags"]], o["areas_own"]), (["Backup", "Prod"], [1, 1], ["Medien"]))
        self.assertTrue(db.q("SELECT * FROM audit_log WHERE action LIKE '%2 Geräte%'"))

    def test_bulk_refuses_nonsense_and_deletes_only_alone(self):
        for body in ({"ids": []}, {"ids": [self.host], "type": "gibtsnicht"}, {"ids": [self.host], "maint_hours": "x"},
                     {"ids": [self.host], "delete": True, "room": "x"}):
            with self.assertRaises(HTTPException):
                devlist.bulk(body)
        devlist.bulk({"ids": [self.sw], "delete": True})
        self.assertIsNone(db.one("SELECT id FROM devices WHERE id=?", (self.sw,)))
        self.assertIsNotNone(db.one("SELECT id FROM devices WHERE id=?", (self.host,)))

    def test_guests_are_hidden_silent_and_stay_known(self):
        from app import alarm, main, scanner, tasks
        db.x("INSERT INTO checks(device_id,name,kind,target,status,enabled) VALUES(?,?,?,?,?,1)", (self.sw, "Ping", "ping", "x", "down"))
        db.x("INSERT INTO checks(device_id,name,kind,target,status,enabled) VALUES(?,?,?,?,?,0)", (self.sw, "HTTP", "http", "x", "unknown"))
        db.insert("links", {"a_id": self.sw, "b_id": self.host, "kind": "cable"})
        with self.assertRaises(HTTPException):                                                # auf dem Host läuft die VM: kein Gast
            devlist.bulk({"ids": [self.host], "guest": True})
        self.assertEqual(devlist.bulk({"ids": [self.sw], "guest": True})["changed"], 1)
        self.assertEqual(devlist.bulk({"ids": [self.sw], "guest": True})["changed"], 0)       # zweimal schadet nicht
        with self.assertRaises(HTTPException):
            devlist.bulk({"ids": [self.sw], "guest": True, "room": "x"})
        self.assertEqual([g["name"] for g in devlist.guests()["guests"]], ["Switch"])
        self.assertNotIn(self.sw, [r["id"] for r in devlist.overview()["rows"]])
        self.assertNotIn(self.sw, [r["id"] for r in reports.patchstate()["rows"]])
        self.assertEqual(db.q("SELECT enabled FROM checks WHERE device_id=? ORDER BY id", (self.sw,)), [{"enabled": 0}, {"enabled": 0}])
        self.assertTrue(alarm.in_maintenance({"id": self.sw, "meta": {}}))                    # Gäste melden nie, auch ohne die Spalte in der Abfrage
        self.assertFalse(alarm.in_maintenance({"id": self.host, "meta": {}}))
        self.assertFalse([t for t in tasks.derived() if t.get("device_id") == self.sw])

        class Req:
            class state:
                user = {"username": "admin", "role": "admin"}
        st = main._state(Req)
        self.assertEqual((self.sw in [d["id"] for d in st["devices"]], st["guests"], st["links"], [c for c in st["checks"] if c.get("device_id") == self.sw]),
                         (False, 1, [], []))
        # das Gerät bleibt bekannt: ein Fund mit seiner Adresse wird nicht neu angelegt
        self.assertIsNotNone(db.one("SELECT id FROM devices WHERE ip='192.168.1.2' AND guest=1"))
        devlist.bulk({"ids": [self.sw], "guest": False})
        self.assertEqual(db.q("SELECT enabled FROM checks WHERE device_id=? ORDER BY id", (self.sw,)), [{"enabled": 1}, {"enabled": 0}])   # nur was vorher an war
        self.assertIn(self.sw, [r["id"] for r in devlist.overview()["rows"]])
        self.assertEqual(len(main._state(Req)["links"]), 1)
        self.assertTrue(scanner is not None)

    def test_discovery_can_become_a_guest(self):
        from app import main
        db.x("INSERT INTO discoveries(ip,mac,vendor,hostname,guess,last_seen,first_seen,state) VALUES(?,?,?,?,?,?,?,'pending')",
             ("192.168.1.77", "aa:bb:cc:dd:ee:ff", "Apple", "iphone-von-besuch", {"type": "smartphone"}, db.now(), db.now()))
        did = db.one("SELECT id FROM discoveries")["id"]
        main.discovery(str(did), "guest")
        self.assertIsNone(db.one("SELECT id FROM discoveries"))
        g = devlist.guests()["guests"]
        self.assertEqual((len(g), g[0]["mac"], g[0]["ip"]), (1, "aa:bb:cc:dd:ee:ff", "192.168.1.77"))

