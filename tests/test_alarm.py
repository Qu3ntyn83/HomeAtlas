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

    def test_processes_and_log_hits(self):
        self.report(50, procs=[{"name": "nginx", "kind": "proc", "ok": False}, {"name": "docker.service", "kind": "unit", "ok": True}],
                    logs=[{"name": "Kernel: Speichermangel", "count": 2, "last": "Out of memory: Killed process 123 (java)"}])
        self.assertEqual(len(self.sent), 1)                    # der Logtreffer geht sofort raus, der Prozess wartet auf die Bestätigung
        self.assertIn("Speichermangel", self.sent[0])
        self.report(50, procs=[{"name": "nginx", "kind": "proc", "ok": False}], logs=[{"name": "Kernel: Speichermangel", "count": 3, "last": "x"}])
        self.assertEqual(len(self.sent), 2)                    # zweite Meldung: Prozess bestätigt; dasselbe Logmuster schweigt eine Stunde
        self.assertIn("Prozess nginx läuft nicht", self.sent[1])
        r = db.one("SELECT meta FROM devices WHERE id=?", (self.host,))["meta"]["report"]
        self.assertEqual((r["logs"][0]["count"], r["logs"][0]["last"]), (5, "x"))                 # Treffer summieren sich
        keys = {k: lvl for k, lvl, _ in reports.problems(r, db.now())}
        self.assertEqual(keys, {"proc:nginx": "bad", "log:Kernel: Speichermangel": "warn"})
        self.report(50)                                        # ohne neue Treffer bleibt der Hinweis einen Tag stehen
        r = db.one("SELECT meta FROM devices WHERE id=?", (self.host,))["meta"]["report"]
        self.assertIn("log:Kernel: Speichermangel", [k for k, _, _ in reports.problems(r, db.now())])
        self.assertEqual([k for k, _, _ in reports.problems(r, db.now() + 90000) if k != "stale"], [])

    def test_acknowledged_check_is_not_open_until_it_recovers(self):
        from fastapi import HTTPException

        from app import devlist
        db.x("INSERT INTO checks(device_id,name,kind,target,status,enabled,ever_up,fails) VALUES(?,?,?,?,?,?,?,?)", (self.vm, "HTTP", "http", "http://x", "up", 1, 1, 0))
        c = db.one("SELECT * FROM checks")
        with self.assertRaises(HTTPException):
            monitor.ack(c["id"], {})                           # läuft: nichts zu quittieren
        db.x("UPDATE checks SET status='down', since=? WHERE id=?", (db.now(), c["id"]))
        row = lambda: next(r for r in devlist.overview()["rows"] if r["id"] == self.vm)   # noqa: E731
        self.assertEqual((row()["level"], row()["down"]), ("bad", ["HTTP"]))
        monitor.ack(c["id"], {"note": "  warte auf Image ", "hours": 24})
        light = next(x for x in monitor.light() if x["id"] == c["id"])
        self.assertEqual((light["ack"], light["ack_note"]), (True, "warte auf Image"))
        self.assertEqual((row()["level"], row()["down"]), ("ok", []))
        db.x("UPDATE checks SET ack_until=? WHERE id=?", (db.now() - 5, c["id"]))          # Frist vorbei: wieder offen
        self.assertFalse(next(x for x in monitor.light() if x["id"] == c["id"])["ack"])
        monitor.ack(c["id"], {})
        monitor.record(db.one("SELECT * FROM checks"), True, 12.0, None)                    # läuft wieder: Quittung erledigt
        self.assertIsNone(db.one("SELECT ack_at FROM checks")["ack_at"])
        monitor.unack(c["id"])

