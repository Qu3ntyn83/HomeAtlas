import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import alarm, db, monitor, reports, tasks

BASE = {"host": "host", "ips": ["192.168.1.20"], "interval_min": 5, "updates": {"total": 0}}


class AlarmTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for key, value in (("DATA", Path(self.tmp.name)), ("DB", Path(self.tmp.name) / "test.db")):
            p = patch.object(db, key, value)
            p.start()
            self.addCleanup(p.stop)
        db.init()
        monitor.init()
        self.host = db.insert("devices", {"name": "Host", "ip": "192.168.1.20", "type": "server"})
        self.vm = db.insert("devices", {"name": "VM", "ip": "192.168.1.21", "type": "vm", "parent_id": self.host})
        self.sent = []
        p = patch.object(monitor, "queue", lambda text, area="other", event="down": self.sent.append(text))
        p.start()
        self.addCleanup(p.stop)

    def report(self, pct, **extra):
        now = db.now()
        return reports.store(reports.normalize({**BASE, "now": now, "disks": [{"mount": "/", "used_pct": pct, "size_gb": 100}], **extra}, now))

    def test_confirm_before_alert_and_no_flapping(self):
        self.report(95)
        self.assertEqual(self.sent, [])                        # erste Meldung: noch abwarten
        self.report(95)
        self.assertEqual(len(self.sent), 1)                    # zweite in Folge: Alarm
        for pct in (91, 95, 91, 93, 95):                       # pendelt um die Schwelle: kein weiterer Alarm
            self.report(pct)
        self.assertEqual(len(self.sent), 1)
        for _ in range(3):                                     # dreimal in Folge darunter: behoben
            self.report(80)
        self.report(95)
        self.report(95)
        self.assertEqual(len(self.sent), 2)                    # danach ist es ein neues Problem

    def test_urgent_problems_do_not_wait(self):
        self.report(50, health={"smart": [{"dev": "sda", "ok": False}]})
        self.assertEqual(len(self.sent), 1)

    def test_maintenance_holds_alerts_and_is_inherited(self):
        alarm.set_maintenance(self.host, {"hours": 1})
        self.assertTrue(alarm.in_maintenance(db.one("SELECT * FROM devices WHERE id=?", (self.vm,))))    # die VM erbt vom Wirt
        self.report(95)
        self.report(95)
        self.assertEqual(self.sent, [])
        db.x("INSERT INTO checks(device_id,name,kind,target,status,enabled,ever_up,fails) VALUES(?,?,?,?,?,?,?,?)", (self.vm, "Ping", "ping", "192.168.1.21", "up", 1, 1, 1))
        c = db.one("SELECT * FROM checks")
        monitor.record(c, False, None, "keine Antwort")
        self.assertEqual(db.one("SELECT status FROM checks")["status"], "down")                          # erfasst, aber nicht gemeldet
        self.assertEqual(self.sent, [])
        alarm.set_maintenance(self.host, {"hours": 0})
        reports.tick()
        self.assertEqual(len(self.sent), 1)                    # Problem besteht nach der Wartung noch: jetzt kommt die Nachricht
        m = db.one("SELECT meta FROM devices WHERE id=?", (self.host,))["meta"]
        db.update("devices", self.host, {"meta": {**m, "maint_until": db.now() - 5}})
        alarm.tick()
        self.assertNotIn("maint_until", db.one("SELECT meta FROM devices WHERE id=?", (self.host,))["meta"])
        self.assertIn("weiterhin ausgefallen: Ping", self.sent[-1])

    def test_ack_removes_task_until_problem_is_gone(self):
        self.report(95)
        self.assertEqual(reports.patchstate()["rows"][0]["level"], "bad")
        alarm.set_ack(self.host, {"key": "disk:/"})
        row = reports.patchstate()["rows"][0]
        self.assertEqual((row["level"], row["problems"][0]["ack"]), ("ok", True))
        self.assertFalse([t for t in tasks.derived() if t["key"].startswith("rep:")])
        self.report(50)                                        # Problem weg: die Quittung verfällt
        self.assertNotIn("report_ack", db.one("SELECT meta FROM devices WHERE id=?", (self.host,))["meta"])
        self.report(95)
        self.assertEqual(reports.patchstate()["rows"][0]["level"], "bad")
