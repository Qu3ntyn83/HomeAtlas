import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from app import audit, db, jobs, monitor, reports

REP = {"host": "host", "ips": ["192.168.1.20"], "interval_min": 5, "updates": {"total": 4, "security": 1, "manager": "apt"}}


class JobTests(unittest.TestCase):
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
        self.dev = db.insert("devices", {"name": "Host", "ip": "192.168.1.20", "type": "server"})
        self.sent = []
        p = patch.object(monitor, "queue", lambda text, area="other", event="down": self.sent.append(text))
        p.start()
        self.addCleanup(p.stop)

    def report(self, **can):
        now = db.now()
        return reports.store(reports.normalize({**REP, "now": now, "can": can}, now))

    def err(self, fn, *a, **k):
        with self.assertRaises(HTTPException) as cm:
            fn(*a, **k)
        return cm.exception.status_code, cm.exception.detail

    def test_needs_reporter_and_local_permission(self):
        self.assertEqual(self.err(jobs.create, self.dev, "update")[0], 409)            # kein Melder
        self.report()
        code, text = self.err(jobs.create, self.dev, "update")
        self.assertEqual(code, 409)
        self.assertIn("ALLOW_UPDATE=1", text)                                          # sagt, was auf dem Rechner zu tun ist
        self.report(update=True)
        self.assertIn("ALLOW_REBOOT=1", self.err(jobs.create, self.dev, "reboot")[1])
        self.assertEqual(self.err(jobs.create, self.dev, "format")[0], 400)

    def test_job_roundtrip(self):
        self.report(update=True, reboot=True)
        j = jobs.post_job({"device_id": self.dev, "action": "update", "reboot": True, "remember": True})
        self.assertEqual((j["status"], j["reboot"]), ("pending", True))
        self.assertTrue(db.one("SELECT meta FROM devices WHERE id=?", (self.dev,))["meta"]["update_reboot"])
        self.assertEqual(self.err(jobs.create, self.dev, "update")[0], 409)            # nur ein Auftrag gleichzeitig
        self.assertNotIn("job", reports.store(reports.normalize({**REP, "now": db.now(), "can": {}}, db.now())))   # Melder ohne Freigabe bekommt ihn nicht
        out = self.report(update=True, reboot=True)
        self.assertEqual((out["job"]["action"], out["job"]["reboot"]), ("update", True))
        self.assertNotIn("job", self.report(update=True, reboot=True))                  # wird nur einmal übergeben
        self.assertEqual(self.err(jobs.finish, {"id": j["id"], "secret": "falsch", "rc": 0})[0], 404)
        jobs.finish({"id": j["id"], "secret": out["job"]["secret"], "rc": 0, "output": "x" * 20000})
        row = jobs.get_jobs(self.dev)["jobs"][0]
        self.assertEqual((row["status"], row["rc"], len(row["output"])), ("done", 0, jobs.OUT_MAX))
        self.assertIn("erledigt", self.sent[-1])
        self.assertEqual(self.err(jobs.finish, {"id": j["id"], "secret": out["job"]["secret"], "rc": 0})[0], 404)   # nicht zweimal
        self.assertEqual(reports.patchstate()["rows"][0]["job"]["status"], "done")
        self.assertTrue(db.q("SELECT * FROM audit_log WHERE action LIKE '%Updates einspielen%'"))

    def test_failed_cancel_and_stale(self):
        self.report(update=True)
        j = jobs.create(self.dev, "update")
        self.assertFalse(j["reboot"])                                                   # Neustart nicht freigegeben: bleibt aus
        jobs.cancel(j["id"])
        j2 = jobs.create(self.dev, "update")
        out = self.report(update=True)
        self.assertEqual(self.err(jobs.cancel, j2["id"])[0], 409)                       # schon beim Melder
        jobs.finish({"id": j2["id"], "secret": out["job"]["secret"], "rc": 100, "output": "E: dpkg"})
        self.assertIn("fehlgeschlagen", self.sent[-1])
        j3 = jobs.create(self.dev, "update")
        db.x("UPDATE jobs SET created=? WHERE id=?", (db.now() - 7 * 3600, j3["id"]))
        jobs.tick()
        self.assertEqual(jobs.latest(self.dev)["status"], "failed")

    def test_snapshot_before_update(self):
        integ = db.insert("integrations", {"kind": "proxmox", "name": "pve", "config": {"host": "pve", "token_id": "a@pve!t", "token_secret": "s"}, "enabled": 1})
        db.update("devices", self.dev, {"type": "vm", "ext_id": "guest/101", "integration_id": integ, "meta": {"node": "pve1", "vmid": 101}})
        self.report(update=True)
        calls = []
        j = jobs.create(self.dev, "update", snap=True, post=lambda p, b: (calls.append((p, b)) or (200, "{}")))
        self.assertEqual(calls[0][0], "/nodes/pve1/qemu/101/snapshot")
        self.assertTrue(j["snapshot"].startswith("homeatlas-") and calls[0][1]["snapname"] == j["snapshot"])
        jobs.cancel(j["id"])
        code, text = self.err(jobs.create, self.dev, "update", snap=True, post=lambda p, b: (403, "nein"))
        self.assertEqual(code, 502)
        self.assertIn("VM.Snapshot", text)
        self.assertIsNone(db.one("SELECT id FROM jobs WHERE status='pending'"))         # ohne Snapshot kein Auftrag

    def test_dockhand(self):
        host = db.insert("devices", {"name": "D-Dock-01", "ip": "192.168.1.41", "type": "vm"})
        n8n = db.insert("devices", {"name": "n8n", "type": "container", "parent_id": host, "meta": {"image": "n8nio/n8n:latest"}})
        dh = db.insert("devices", {"name": "dockhand", "type": "container", "parent_id": host, "meta": {"image": "fnsys/dockhand:latest"}})
        integ = db.one("SELECT * FROM integrations WHERE id=?", (db.insert("integrations", {"kind": "dockhand", "name": "dh", "enabled": 1,
                       "config": {"url": "http://dockhand:3000", "token": "dh_x"}}),))
        calls = []

        def call(method, path, body=None):
            calls.append((method, path, body))
            if path == "/api/environments":
                return [{"id": 1, "name": "local"}]
            if path.startswith("/api/containers/pending-updates"):
                return {"updates": [{"containerId": "abc", "containerName": "/n8n", "currentImage": "docker.n8n.io/n8nio/n8n:latest"},
                                    {"containerId": "dh1", "containerName": "dockhand"}, {"containerId": "zzz", "containerName": "unbekannt"}]}
            return {"ok": True}
        status = jobs.sync_dockhand(integ, call)
        self.assertIn("3 Container", status)
        self.assertIn("1 ohne Gerät", status)
        meta = db.one("SELECT meta FROM devices WHERE id=?", (n8n,))["meta"]
        self.assertEqual((meta["dockhand"]["cid"], meta["updates"][0]["available"]), ("abc", True))
        self.assertIn(("POST", "/api/containers/check-updates?env=1", {}), calls)
        self.assertEqual(self.err(jobs.dockhand_update, n8n, call)[0], 403)             # Haken in der Anbindung fehlt
        db.update("integrations", integ["id"], {"config": {**integ["config"], "control": "1"}})
        with patch("threading.Timer"):
            r = jobs.dockhand_update(n8n, call)
        self.assertTrue(r["ok"])
        self.assertIn(("POST", "/api/containers/batch-update?env=1", {"containerIds": ["abc"]}), calls)
        self.assertEqual(self.err(jobs.dockhand_update, dh, call)[0], 409)              # Dockhand aktualisiert sich nicht selbst
        jobs.sync_dockhand(db.one("SELECT * FROM integrations WHERE id=?", (integ["id"],)), lambda m, p, b=None: [{"id": 1}] if p == "/api/environments" else [])
        meta = db.one("SELECT meta FROM devices WHERE id=?", (n8n,))["meta"]
        self.assertNotIn("dockhand", meta)                                              # Update durch: Hinweis verschwindet
        self.assertFalse([u for u in meta["updates"] if u["source"] == "dockhand"])
