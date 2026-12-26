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
