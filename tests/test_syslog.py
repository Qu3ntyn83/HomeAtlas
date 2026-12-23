import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import alarm, db, monitor, syslog


class SyslogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for key, value in (("DATA", Path(self.tmp.name)), ("DB", Path(self.tmp.name) / "test.db")):
            p = patch.object(db, key, value)
            p.start()
            self.addCleanup(p.stop)
        db.init()
        monitor.init()
        self.sw = db.insert("devices", {"name": "Switch", "ip": "192.168.1.2", "type": "switch"})
        self.sent = []
        p = patch.object(monitor, "queue", lambda text, area="other", event="down": self.sent.append(text))
        p.start()
        self.addCleanup(p.stop)
        syslog._buf.clear()
        syslog._rate.clear()
        syslog._told.clear()

    def test_parse_formats(self):
        self.assertEqual(syslog.parse(b"<28>Dec 23 20:15:01 sw1 stp[212]: Topology change on port 7"),
                         {"sev": 4, "app": "stp", "msg": "Topology change on port 7"})
        self.assertEqual(syslog.parse("<131>1 2026-12-23T20:15:01Z fw1 filterlog 123 - - disk is failing"),
                         {"sev": 3, "app": "filterlog", "msg": "disk is failing"})
        self.assertEqual(syslog.parse(b"<14>Dec  3 01:02:03 ap hostapd: station joined")["sev"], 6)
        self.assertEqual(syslog.parse(b"ohne alles")["sev"], 6)
        self.assertEqual(syslog.parse(b"<11>kaputt\x00\x01 \xff ende")["sev"], 3)             # Müll bringt nichts zum Absturz

    def test_filter_store_alert_and_limits(self):
        cfg, devs = syslog._cfg(), syslog._devices()
        self.assertEqual((cfg["on"], cfg["port"], cfg["min"], cfg["alert"]), (False, 514, 4, 2))
        self.assertEqual(syslog.handle(b"<14>Dec 23 20:15:01 sw1 dhcp: lease renewed", "192.168.1.2", cfg, devs), "dropped")   # Info: weg
        self.assertEqual(syslog.handle(b"<28>Dec 23 20:15:01 sw1 stp: Topology change", "192.168.1.2", cfg, devs), "kept")
        self.assertEqual(self.sent, [])                                                       # Warnung: aufheben, nicht melden
        syslog.handle(b"<26>Dec 23 20:15:01 sw1 env: Fan 2 failed", "192.168.1.2", cfg, devs)
        syslog.handle(b"<26>Dec 23 20:15:02 sw1 env: Fan 2 failed", "192.168.1.2", cfg, devs)
        self.assertEqual(len(self.sent), 1)                                                   # kritisch: einmal melden, nicht bei jeder Zeile
        self.assertIn("Switch: Kritisch – env: Fan 2 failed", self.sent[0])
        syslog.handle(b"<28>Dec 23 20:15:01 x y: von fremd", "10.9.9.9", cfg, devs)
        self.assertEqual(syslog.flush(), 4)
        r = syslog.get_syslog()
        self.assertEqual((r["total"], r["rows"][0]["device"], r["rows"][1]["device"], r["rows"][1]["sev"]), (4, None, "Switch", 2))
        self.assertEqual(len(syslog.get_syslog(device_id=self.sw)["rows"]), 3)
        self.assertEqual(len(syslog.get_syslog(q="fan")["rows"]), 2)
        self.assertEqual(len(syslog.get_syslog(sev=3)["rows"]), 2)
        for i in range(60):                                                                   # Flut von einem Absender: gedeckelt
            syslog.handle(f"<28>Dec 23 20:15:01 sw1 loop: {i}".encode(), "192.168.1.9", cfg, devs, now=1_800_000_000)
        self.assertEqual(syslog.flush(), syslog.PER_MIN)

    def test_patterns_and_maintenance(self):
        db.x("INSERT OR REPLACE INTO settings(key,value) VALUES('syslog_patterns',?)", ("# Kommentar\nAnmeldung|login failed\nkaputt|([\n",))
        cfg, devs = syslog._cfg(), syslog._devices()
        self.assertEqual([n for n, _ in cfg["patterns"]], ["Anmeldung"])                      # ein kaputtes Muster wird übergangen
        self.assertEqual(syslog.handle(b"<14>Dec 23 20:15:01 sw1 auth: Login failed for admin", "192.168.1.2", cfg, devs), "kept")   # Info, aber Muster trifft
        self.assertIn("Anmeldung", self.sent[0])
        alarm.set_maintenance(self.sw, {"hours": 1})
        syslog._told.clear()
        syslog.handle(b"<26>Dec 23 20:15:01 sw1 env: PSU failed", "192.168.1.2", cfg, syslog._devices())
        self.assertEqual(len(self.sent), 1)                                                   # in Wartung: aufheben, nicht melden
        syslog.flush()
        db.x("UPDATE syslog SET ts=ts-? WHERE msg LIKE '%PSU%'", (9 * 86400,))
        syslog.prune(7)
        self.assertEqual(db.one("SELECT count(*) n FROM syslog")["n"], 1)

    def test_udp_end_to_end(self):
        import socket
        import threading
        import time
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        db.update("devices", self.sw, {"ip": "127.0.0.1"})
        db.x("INSERT OR REPLACE INTO settings(key,value) VALUES('syslog_enabled','1')")
        db.x("INSERT OR REPLACE INTO settings(key,value) VALUES('syslog_port',?)", (str(port),))
        syslog._stop.clear()
        threading.Thread(target=syslog._loop, daemon=True).start()
        c = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        for _ in range(60):
            if syslog.STATUS["running"]:
                break
            time.sleep(0.1)
        self.assertTrue(syslog.STATUS["running"], syslog.STATUS)
        c.sendto(b"<27>Dec 23 20:15:01 sw1 link: Port 3 flapping", ("127.0.0.1", port))
        for _ in range(80):
            if db.one("SELECT count(*) n FROM syslog")["n"]:
                break
            time.sleep(0.1)
        row = db.one("SELECT * FROM syslog")
        self.assertEqual((row["device_id"], row["sev"], row["app"], row["msg"]), (self.sw, 3, "link", "Port 3 flapping"))
        syslog._stop.set()
        for _ in range(60):
            if not syslog.STATUS["running"]:
                break
            time.sleep(0.1)
        syslog._stop.clear()
        self.assertFalse(syslog.STATUS["running"])
