"""TLS-Dienste werden per HTTPS geprüft, nicht per nacktem TCP-Connect.

Ein TCP-Check auf z. B. PBS (8007) baut die Verbindung auf und schließt sie ohne TLS.
Der Dienst schreibt dann jede Minute „failed to check for TLS handshake“ ins Log.
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import db, monitor


class PlanTlsTests(unittest.TestCase):
    def test_tls_ports_become_https_checks(self):
        dev = {"id": 1, "type": "server", "ip": "192.168.178.7", "ports": [22, 8007, 8006, 443], "url": ""}
        checks = {(c["kind"], c["port"]): c for c in monitor.plan([dev], {"servers"})}
        self.assertEqual(checks[("http", 8007)]["target"], "https://192.168.178.7:8007/")
        self.assertEqual(checks[("http", 8006)]["target"], "https://192.168.178.7:8006/")
        self.assertEqual(checks[("http", 443)]["target"], "https://192.168.178.7/")
        self.assertIn(("tcp", 22), checks)
        self.assertNotIn(("tcp", 8007), checks)

    def test_plain_ports_stay_tcp(self):
        dev = {"id": 2, "type": "server", "ip": "192.168.178.9", "ports": [5432, 3306], "url": ""}
        kinds = {(c["kind"], c["port"]) for c in monitor.plan([dev], {"servers"})}
        self.assertEqual(kinds, {("ping", None), ("tcp", 3306), ("tcp", 5432)})


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for key, value in (("DATA", Path(self.tmp.name)), ("DB", Path(self.tmp.name) / "test.db")):
            p = patch.object(db, key, value)
            p.start()
            self.addCleanup(p.stop)
        db.init()
        monitor.init()

    def test_init_converts_old_auto_tcp_checks(self):
        db.x("INSERT INTO checks(device_id,name,kind,target,port,source) VALUES(1,'Proxmox Backup (Port 8007)','tcp','192.168.178.7',8007,'auto')")
        db.x("INSERT INTO checks(device_id,name,kind,target,port,source) VALUES(1,'HTTPS (Port 443)','tcp','192.168.178.7',443,'auto')")
        db.x("INSERT INTO checks(device_id,name,kind,target,port,source) VALUES(1,'SSH (Port 22)','tcp','192.168.178.7',22,'auto')")
        db.x("INSERT INTO checks(device_id,name,kind,target,port,source) VALUES(1,'Eigener Check','tcp','192.168.178.7',8006,'manual')")
        monitor.init()
        rows = {r["name"]: r for r in db.q("SELECT name,kind,target,port FROM checks")}
        self.assertEqual(rows["Proxmox Backup (HTTPS 8007)"]["kind"], "http")
        self.assertEqual(rows["Proxmox Backup (HTTPS 8007)"]["target"], "https://192.168.178.7:8007/")
        self.assertEqual(rows["HTTPS (HTTPS 443)"]["target"], "https://192.168.178.7/")
        self.assertEqual(rows["SSH (Port 22)"]["kind"], "tcp")
        self.assertEqual(rows["Eigener Check"]["kind"], "tcp")  # manuelle Checks bleiben unangetastet

    def test_generate_does_not_duplicate_after_migration(self):
        db.x("INSERT INTO checks(device_id,name,kind,target,port,source) VALUES(1,'Proxmox Backup (Port 8007)','tcp','192.168.178.7',8007,'auto')")
        monitor.init()
        have = {(c["device_id"], c["kind"], c["target"], c["port"]) for c in db.q("SELECT device_id,kind,target,port FROM checks")}
        planned = monitor.plan([{"id": 1, "type": "server", "ip": "192.168.178.7", "ports": [8007], "url": ""}], {"servers"})
        new = [c for c in planned if (c["device_id"], c["kind"], c["target"], c["port"]) not in have and c["kind"] != "ping"]
        self.assertEqual(new, [])


if __name__ == "__main__":
    unittest.main()
