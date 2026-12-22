import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db, monitor, reports, tasks


class TaskTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for key, value in (("DATA", Path(self.tmp.name)), ("DB", Path(self.tmp.name) / "test.db")):
            p = patch.object(db, key, value)
            p.start()
            self.addCleanup(p.stop)
        db.init()
        monitor.init()
        self.sent = []
        p = patch.object(monitor, "queue", lambda text, area="other", event="down": self.sent.append(text))
        p.start()
        self.addCleanup(p.stop)
        app = FastAPI()

        @app.middleware("http")
        async def user(request, call_next):
            request.state.user = {"username": "tester", "role": "write"}
            return await call_next(request)

        app.include_router(tasks.router)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.srv = db.insert("devices", {"name": "Proxmox", "ip": "10.0.0.2", "type": "server", "status": "online"})
        self.sw = db.insert("devices", {"name": "Switch", "type": "switch", "status": "offline"})

    def test_recurring_moves_on_and_single_closes(self):
        now = db.now()
        a = self.client.post("/api/tasks", json={"title": "Wiederherstellung testen", "every_days": 90}).json()["id"]
        b = self.client.post("/api/tasks", json={"title": "USV tauschen", "due": "2020-01-01", "device_id": self.srv}).json()["id"]
        got = self.client.get("/api/tasks").json()
        st = {t["id"]: t for t in got["tasks"]}
        self.assertEqual((st[a]["state"], st[b]["state"], st[b]["device"], st[b]["area"]), ("open", "overdue", "Proxmox", "servers"))
        self.client.post(f"/api/tasks/{a}/done", json={})
        self.client.post(f"/api/tasks/{b}/done", json={})
        got = self.client.get("/api/tasks").json()
        self.assertEqual([t["id"] for t in got["tasks"]], [a])
        self.assertGreater(got["tasks"][0]["due"], now + 89 * 86400)
        self.assertEqual(got["tasks"][0]["last_by"], "tester")
        self.assertEqual([t["id"] for t in got["done"]], [b])
        self.client.post(f"/api/tasks/{b}/done", json={"undo": True})
        self.assertEqual(len(self.client.get("/api/tasks").json()["tasks"]), 2)
        self.assertEqual(self.client.post("/api/tasks", json={"title": " "}).status_code, 400)

    def test_overdue_told_once(self):
        self.client.post("/api/tasks", json={"title": "Filter reinigen", "due": "2020-01-01"})
        tasks.tick()
        tasks.tick()
        self.assertEqual(self.sent, ["🗓️ Aufgabe fällig: Filter reinigen"])

    def test_derived_and_lage(self):
        reports.store(reports.normalize({"host": "pve", "ips": ["10.0.0.2"], "updates": {"total": 4, "security": 2},
                                         "disks": [{"mount": "/", "used_pct": 96}]}, db.now()))
        d = tasks.derived()
        self.assertEqual([t["title"] for t in d], ["Platz schaffen: Proxmox", "Sicherheitsupdates einspielen: Proxmox"])
        areas = {a["key"]: a for a in self.client.get("/api/lage").json()["areas"]}
        self.assertEqual(areas["servers"]["level"], "bad")
        self.assertEqual(len(areas["servers"]["todo"]), 2)
        self.assertEqual((areas["network"]["level"], areas["network"]["offline"][0]["name"]), ("bad", "Switch"))
        self.assertNotIn("smarthome", areas)                       # leere Bereiche fehlen
        reports.store(reports.normalize({"host": "pve", "ips": ["10.0.0.2"], "updates": {"total": 0}}, db.now()))
        self.assertEqual(tasks.derived(), [])                      # Ursache behoben: Aufgabe weg


if __name__ == "__main__":
    unittest.main()
