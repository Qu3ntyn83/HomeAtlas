import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from app import audit, control, db, monitor, services


class ControlTests(unittest.TestCase):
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
        p = patch.object(control.threading, "Timer", lambda *a, **k: type("T", (), {"start": lambda self: None})())
        p.start()
        self.addCleanup(p.stop)
        self.calls = []

    def docker(self, allow=True):
        i = db.insert("integrations", {"kind": "docker", "enabled": 1, "name": "dock", "config": {"url": "", "control": "1" if allow else ""}})
        self.ctr = db.insert("devices", {"name": "immich", "type": "container", "integration_id": i, "ext_id": "ctr/immich"})
        self.own = db.insert("devices", {"name": "homeatlas", "type": "container", "integration_id": i, "ext_id": "ctr/homeatlas"})
        return i

    def test_docker_paths_and_audit(self):
        self.docker()
        with patch.object(control, "_unix_post", lambda sock, path: self.calls.append(path) or (204, "")):
            self.assertEqual(control.act(self.ctr, "restart")["result"], "ausgeführt")
            control.act(self.ctr, "start")
        self.assertEqual(self.calls, ["/containers/immich/restart?t=30", "/containers/immich/start"])
        ev = audit.get_audit()["events"]
        self.assertEqual([(e["action"], e["ok"]) for e in ev], [("Starten: immich", 1), ("Neu starten: immich", 1)])

    def test_refusals(self):
        self.docker()
        with self.assertRaisesRegex(HTTPException, "nicht selbst"):
            control.act(self.own, "stop")
        with self.assertRaises(HTTPException):
            control.act(self.ctr, "delete")
        plain = db.insert("devices", {"name": "pc", "type": "client"})
        with self.assertRaisesRegex(HTTPException, "Steuern geht nur"):
            control.act(plain, "restart")
        with patch.object(control, "_unix_post", lambda sock, path: (403, "")):
            with self.assertRaisesRegex(HTTPException, "socket-proxy"):
                control.act(self.ctr, "restart")
        self.assertEqual(audit.get_audit()["events"][0]["ok"], 0)                 # die abgelehnte Aktion steht im Protokoll

    def test_needs_permission(self):
        self.docker(allow=False)
        with patch.object(control, "_unix_post", lambda sock, path: self.calls.append(path) or (204, "")):
            with self.assertRaisesRegex(HTTPException, "nicht erlaubt"):
                control.act(self.ctr, "restart")
        self.assertEqual(self.calls, [])

    def test_proxmox_verbs(self):
        integ = {"kind": "proxmox", "config": {"host": "pve", "token_id": "a@pve!t", "token_secret": "s"}}
        vm = {"name": "vm", "type": "vm", "ext_id": "guest/101", "meta": {"vmid": 101, "node": "pve1"}}
        ct = {"name": "ct", "type": "lxc", "ext_id": "guest/102", "meta": {"vmid": 102, "node": "pve1"}}
        post = lambda p: self.calls.append(p) or (200, "{}")                      # noqa: E731
        control.proxmox_action(integ, vm, "stop", post)
        control.proxmox_action(integ, ct, "restart", post)
        self.assertEqual(self.calls, ["/nodes/pve1/qemu/101/status/shutdown", "/nodes/pve1/lxc/102/status/reboot"])
        with self.assertRaisesRegex(RuntimeError, "VM.PowerMgmt"):
            control.proxmox_action(integ, vm, "start", lambda p: (403, "Permission check failed"))

    def test_cloudflare_write(self):
        i = db.insert("integrations", {"kind": "cloudflare", "enabled": 1, "config": {"token": "t", "write": "1"}})
        integ = db.one("SELECT * FROM integrations WHERE id=?", (i,))
        recs = [{"id": "r1", "name": "alt.example.de", "type": "A", "content": "1.2.3.4", "proxied": False}]

        def call(method, path, body=None):
            self.calls.append((method, path, body))
            if method == "POST":
                recs.append({"id": "r2", **{k: body[k] for k in ("name", "type", "content", "proxied")}})
            if method == "DELETE":
                recs[:] = [r for r in recs if r["id"] != path.rsplit("/", 1)[1]]
            return {"result": [{"id": "z1", "name": "example.de"}]} if path.startswith("/zones?") else {"result": list(recs), "result_info": {"total_pages": 1}}
        services.sync_cloudflare(integ, get=lambda p: call("GET", p))
        self.calls.clear()
        services.cloudflare_write("add", "CNAME", "Neu.example.de", "tunnel.example.net", True, call)
        self.assertEqual(self.calls[0], ("POST", "/zones/z1/dns_records", {"type": "CNAME", "name": "neu.example.de", "content": "tunnel.example.net", "proxied": True, "ttl": 1}))
        self.assertTrue(db.one("SELECT id FROM names WHERE name='neu.example.de'"))
        services.cloudflare_write("del", "A", "alt.example.de", "", False, call)
        self.assertIn(("DELETE", "/zones/z1/dns_records/r1", None), self.calls)
        with self.assertRaisesRegex(HTTPException, "keine Zone"):
            services.cloudflare_write("add", "A", "x.fremd.org", "1.2.3.4", False, call)
        with self.assertRaisesRegex(HTTPException, "passt nicht"):
            services.cloudflare_write("add", "A", "y.example.de", "kein-ip", False, call)
        db.update("integrations", i, {"config": {"token": "t", "write": ""}})
        with self.assertRaisesRegex(HTTPException, "nicht erlaubt"):
            services.cloudflare_write("add", "A", "z.example.de", "1.2.3.4", False, call)
        self.assertEqual([e["action"] for e in audit.get_audit()["events"]], ["Öffentlichen DNS-Eintrag löschen", "Öffentlichen DNS-Eintrag anlegen"])


if __name__ == "__main__":
    unittest.main()
