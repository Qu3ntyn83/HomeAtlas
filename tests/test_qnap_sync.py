"""Ganzer Abgleich einer QNAP gegen eine Attrappe – der Test, der den Fehler nach dem Firmware-Abruf gefunden hätte."""
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from app import connectors, db, monitor

SYSINFO = """<QDocRoot><authPassed>1</authPassed><model><displayModelName>TS-453D</displayModelName></model>
<firmware><name>QTS</name><version>5.2.0</version><build>20240101</build></firmware>
<func><ownContent><root><server_name>D-File</server_name><serial_number>Q1</serial_number><nic_cnt>1</nic_cnt>
<eth_ip1>127.0.0.1</eth_ip1><eth_mac1>24:5E:BE:00:00:01</eth_mac1><eth_status1>1</eth_status1><eth_max_speed1>1000</eth_max_speed1>
</root></ownContent></func></QDocRoot>"""
STATE = {"new": "5.2.1.2930"}


class Qnap(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _xml(self, body):
        b = body.encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self._xml("<QDocRoot><authPassed>1</authPassed><authSid>abc</authSid></QDocRoot>")

    def do_GET(self):
        if "subfunc=sysinfo" in self.path:
            return self._xml(SYSINFO)
        if "subfunc=firm_update" in self.path:
            return self._xml(f"<QDocRoot><authPassed>1</authPassed><func><ownContent><newVersion>{STATE['new']}</newVersion></ownContent></func></QDocRoot>")
        self._xml("<QDocRoot><authPassed>1</authPassed></QDocRoot>")


class QnapSyncTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 18791), Qnap)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for key, value in (("DATA", Path(self.tmp.name)), ("DB", Path(self.tmp.name) / "test.db")):
            p = patch.object(db, key, value)
            p.start()
            self.addCleanup(p.stop)
        db.init()
        monitor.init()
        p = patch.object(monitor, "queue", lambda *a, **k: None)
        p.start()
        self.addCleanup(p.stop)

    def test_full_sync_with_firmware(self):
        iid = db.insert("integrations", {"kind": "qnap", "enabled": 1, "config": {"host": "http://127.0.0.1", "port": "18791", "user": "admin", "password": "x"}})
        status = connectors.sync(iid)
        self.assertTrue(status.startswith("ok · D-File"), status)
        dev = db.one("SELECT * FROM devices WHERE name='D-File'")
        up = dev["meta"]["updates"][0]
        self.assertEqual((up["key"], up["installed"], up["latest"], up["available"]), ("qnap:firmware", "5.2.0 20240101", "5.2.1.2930", True))
        STATE["new"] = "none"
        self.assertTrue(connectors.sync(iid).startswith("ok"))
        self.assertFalse(db.one("SELECT meta FROM devices WHERE id=?", (dev["id"],))["meta"]["updates"][0]["available"])

    def test_link_device_by_address(self):
        ha = db.insert("devices", {"name": "D-HAOS", "ip": "192.168.178.11", "type": "vm"})
        fw = db.insert("devices", {"name": "D-Firewall", "ip": "192.168.178.1", "type": "firewall", "meta": {"addrs": [{"ip": "10.10.200.254"}]}})
        a = db.insert("integrations", {"kind": "homeassistant", "config": {"host": "http://192.168.178.11:8123"}})
        b = db.insert("integrations", {"kind": "opnsense", "config": {"host": "10.10.200.254"}})
        c = db.insert("integrations", {"kind": "docker", "config": {"url": ""}})
        self.assertEqual((connectors.link_device(a), connectors.link_device(b), connectors.link_device(c)), (ha, fw, None))
        self.assertEqual(db.one("SELECT device_id FROM integrations WHERE id=?", (a,))["device_id"], ha)
        db.x("UPDATE integrations SET device_id=? WHERE id=?", (fw, a))                  # von Hand gesetzt bleibt
        self.assertIsNone(connectors.link_device(a))
        self.assertEqual(connectors.config_host({"host": "https://nas.home.lan:8443/x"}), "nas.home.lan")


if __name__ == "__main__":
    unittest.main()
