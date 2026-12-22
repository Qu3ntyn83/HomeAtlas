import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app import db, insights


class InsightsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for key, value in (("DATA", Path(self.tmp.name)), ("DB", Path(self.tmp.name) / "test.db")):
            p = patch.object(db, key, value)
            p.start()
            self.addCleanup(p.stop)
        db.init()
        app = FastAPI()
        app.include_router(insights.router)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_empty(self):
        self.assertEqual(self.client.get("/api/insights/dashboard").json()["devices"], 0)

    def test_duplicate_ips(self):
        for ip in ("10.0.0.1", "10.0.0.1", " ", " "):
            db.insert("devices", {"name": "test", "ip": ip})
        result = self.client.get("/api/insights/dashboard").json()
        self.assertEqual(len(result["duplicate_ips"]), 1)
        self.assertEqual(result["duplicate_ips"][0]["ip"], "10.0.0.1")

    def test_cycle(self):
        a = db.insert("devices", {"name": "a"})
        b = db.insert("devices", {"name": "b", "parent_id": a})
        db.update("devices", a, {"parent_id": b})
        self.assertEqual(self.client.get(f"/api/insights/impact/{a}").json()["contained_device_ids"], [b])

    def _net(self):
        ids = {}
        for name, typ, parent in (("net", "internet", None), ("fw", "firewall", None), ("sw1", "switch", None),
                                  ("sw2", "switch", None), ("host", "server", None), ("vm", "vm", "host"),
                                  ("nas", "nas", None), ("pc", "pc", None), ("lamp", "other", None), ("lose", "other", None)):
            ids[name] = db.insert("devices", {"name": name, "type": typ, "parent_id": ids.get(parent)})
        for a, b, kind in (("net", "fw", "wan"), ("fw", "sw1", "cable"), ("sw1", "sw2", "cable"), ("sw1", "host", "cable"),
                           ("sw2", "nas", "cable"), ("sw2", "pc", "cable"), ("sw1", "pc", "wlan"), ("host", "lamp", "zigbee"),
                           ("nas", "vm", "api")):
            db.insert("links", {"a_id": ids[a], "b_id": ids[b], "kind": kind})
        return ids

    def _impact(self, i):
        return self.client.get(f"/api/insights/impact/{i}").json()

    def test_paths_switch(self):
        n = self._net()
        r = self._impact(n["sw2"])
        self.assertEqual(r["mode"], "paths")
        # NAS hängt nur an sw2, der PC hat zusätzlich WLAN an sw1
        self.assertEqual(r["possible_network_impact_ids"], [n["nas"]])
        self.assertEqual(r["still_connected_ids"], sorted([n["sw1"], n["pc"]]))
        self.assertEqual(r["unassessed"], 1)

    def test_paths_host(self):
        n = self._net()
        r = self._impact(n["host"])
        self.assertEqual(r["contained_device_ids"], [n["vm"]])
        # die Lampe hängt per Zigbee am Host, die API-Abfrage des NAS ist kein Weg
        self.assertEqual(r["possible_network_impact_ids"], [n["lamp"]])
        self.assertEqual(r["still_connected_ids"], [n["sw1"]])

    def test_paths_uplink(self):
        n = self._net()
        r = self._impact(n["fw"])
        self.assertEqual(len(r["possible_network_impact_ids"]), 7)
        self.assertFalse(r["roots_down"])
        self.assertTrue(self._impact(n["net"])["roots_down"])

    def test_neighbors_without_root(self):
        a = db.insert("devices", {"name": "a", "type": "switch"})
        b = db.insert("devices", {"name": "b", "type": "pc"})
        db.insert("links", {"a_id": a, "b_id": b, "kind": "cable"})
        r = self._impact(a)
        self.assertEqual((r["mode"], r["possible_network_impact_ids"]), ("neighbors", [b]))

    def test_missing(self):
        self.assertEqual(self.client.get("/api/insights/impact/999").status_code, 404)

    def test_history(self):
        a = db.insert("devices", {"name": "a"})
        db.update("devices", a, {"status": "offline"})
        db.update("devices", a, {"status": "offline"})
        first = self.client.get("/api/insights/history?limit=1").json()
        self.assertEqual(first["events"][0]["after_value"]["status"], "offline")
        second = self.client.get("/api/insights/history", params={"before_id": first["next_before_id"]}).json()
        self.assertEqual(len(second["events"]), 1)
        self.assertEqual(second["events"][0]["action"], "insert")

    def test_rollback(self):
        with self.assertRaises(RuntimeError):
            with db.conn() as c:
                c.execute("INSERT INTO devices(name) VALUES ('rollback')")
                raise RuntimeError("rollback")
        self.assertEqual(db.q("SELECT * FROM infrastructure_history"), [])

    def test_init_idempotent(self):
        db.init()
        db.insert("devices", {"name": "test"})
        self.assertEqual(len(db.q("SELECT * FROM infrastructure_history")), 1)
