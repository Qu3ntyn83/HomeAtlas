import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import audit, auth, connectors, db, notify, vault  # noqa: F401 – connectors/notify tragen ihre Geheimfelder ein


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for key, value in (("DATA", Path(self.tmp.name)), ("DB", Path(self.tmp.name) / "test.db")):
            p = patch.object(db, key, value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.dict("os.environ", {"HOMEATLAS_SECRET_KEY": ""})
        p.start()
        self.addCleanup(p.stop)
        db.init()
        auth.bootstrap()
        audit.init()
        auth._fails.clear()


class VaultTests(Base):
    def raw(self, iid):
        with db.conn() as c:
            return json.loads(c.execute("SELECT config FROM integrations WHERE id=?", (iid,)).fetchone()[0])

    def test_roundtrip(self):
        iid = db.insert("integrations", {"kind": "qnap", "config": {"host": "nas", "user": "admin", "password": "geheim"}})
        raw = self.raw(iid)
        self.assertTrue(raw["password"].startswith(vault.PREFIX))
        self.assertEqual(raw["host"], "nas")
        self.assertEqual(db.one("SELECT config FROM integrations WHERE id=?", (iid,))["config"]["password"], "geheim")
        db.update("integrations", iid, {"config": {"host": "nas2", "user": "admin", "password": "neu"}})
        self.assertEqual(db.one("SELECT config FROM integrations WHERE id=?", (iid,))["config"]["password"], "neu")
        self.assertNotIn("neu", json.dumps(self.raw(iid)))

    def test_migration(self):
        with db.conn() as c:
            c.execute("INSERT INTO integrations(kind,config) VALUES('qnap',?)", (json.dumps({"host": "nas", "password": "alt"}),))
        self.assertEqual(db.seal_existing(), 1)
        self.assertEqual(db.seal_existing(), 0)
        self.assertEqual(db.one("SELECT config FROM integrations")["config"]["password"], "alt")

    def test_wrong_key_keeps_ciphertext(self):
        iid = db.insert("integrations", {"kind": "qnap", "config": {"host": "nas", "password": "geheim"}})
        (Path(self.tmp.name) / "secret.key").unlink()          # neuer Host ohne Schlüssel: es entsteht ein anderer
        vault._cache.clear()
        cfg = db.one("SELECT config FROM integrations WHERE id=?", (iid,))["config"]
        self.assertTrue(vault.locked(cfg))
        self.assertIn("nicht lesbar", connectors.sync(iid))

    def test_passphrase_from_env(self):
        with patch.dict("os.environ", {"HOMEATLAS_SECRET_KEY": "eine lange passphrase"}):
            self.assertEqual(vault.unseal(vault.seal("x")), "x")
            self.assertEqual(vault.source(), "env")
        self.assertFalse((Path(self.tmp.name) / "secret.key").exists())


class KeyTests(Base):
    def setUp(self):
        super().setUp()
        app = FastAPI()
        app.middleware("http")(auth.middleware)
        app.include_router(auth.router)
        app.include_router(audit.router)

        @app.get("/api/state")
        def state():
            return {"ok": True}

        @app.post("/api/devices")
        def dev():
            return {"ok": True}

        @app.post("/api/report")
        def report():
            return {"ok": True, "actor": audit.ACTOR.get()}

        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.client.post("/api/auth/setup", json={"username": "admin", "password": "admin-passwort"})

    def key(self, role):
        r = self.client.post("/api/auth/keys", json={"name": role, "role": role})
        self.assertEqual(r.status_code, 200, r.text)
        return {"Authorization": "Bearer " + r.json()["token"]}

    def call(self, method, path, headers):
        self.client.cookies.clear()
        return self.client.request(method, path, headers=headers, json={})

    def test_roles(self):
        rep, read, write = self.key("report"), self.key("read"), self.key("write")
        self.assertEqual(self.call("POST", "/api/report", rep).json()["actor"], "Schlüssel „report“")
        self.assertEqual(self.call("GET", "/api/state", rep).status_code, 403)
        self.assertEqual(self.call("GET", "/api/state", read).status_code, 200)
        self.assertEqual(self.call("POST", "/api/devices", read).status_code, 403)
        self.assertEqual(self.call("POST", "/api/devices", write).status_code, 200)
        for h in (read, write):                                  # nie Admin, nie Kontoverwaltung
            self.assertEqual(self.call("GET", "/api/auth/keys", h).status_code, 403)
            self.assertEqual(self.call("GET", "/api/audit", h).status_code, 403)
        self.assertEqual(self.call("GET", "/api/state", {"Authorization": "Bearer ha_falsch"}).status_code, 401)

    def test_no_admin_role_and_listing_hides_token(self):
        self.assertEqual(self.client.post("/api/auth/keys", json={"name": "x", "role": "admin"}).status_code, 400)
        self.key("read")
        row = self.client.get("/api/auth/keys").json()[0]
        self.assertNotIn("token_hash", row)
        self.assertEqual(self.client.get("/api/audit").json()["events"][0]["action"], "API-Schlüssel anlegen")

    def test_reveal_needs_password(self):
        self.assertEqual(self.client.post("/api/auth/vault/reveal", json={"password": "falsch"}).status_code, 403)
        r = self.client.post("/api/auth/vault/reveal", json={"password": "admin-passwort"})
        self.assertEqual(r.json()["key"], (Path(self.tmp.name) / "secret.key").read_text().strip())


if __name__ == "__main__":
    unittest.main()
