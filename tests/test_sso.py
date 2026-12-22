"""Anmeldung über Kopfzeilen eines vorgeschalteten Proxys (Authentik-Outpost per Forward-Auth)."""
import unittest
from unittest.mock import patch

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app import auth, db
from tests.test_fundament import Base

ENV = {"HOMEATLAS_SSO_PROXIES": "testclient, 10.0.0.0/8", "HOMEATLAS_SSO_ADMIN_GROUPS": "authentik Admins"}
ADMIN = {"X-Authentik-Username": "torsten", "X-Authentik-Groups": "hl-family|authentik Admins"}
FAMILY = {"X-Authentik-Username": "anna", "X-Authentik-Groups": "hl-family"}


class SsoTests(Base):
    def setUp(self):
        super().setUp()
        app = FastAPI()
        app.middleware("http")(auth.middleware)
        app.include_router(auth.router)

        @app.get("/")
        def index(request: Request):
            return {"user": request.state.user["username"], "role": request.state.user["role"]}

        @app.get("/api/state")
        def state(request: Request):
            return {"user": request.state.user["username"]}

        @app.get("/login")
        def login(request: Request):
            return auth.login_page(request, lambda name: {"page": name})

        self.client = TestClient(app, follow_redirects=False)
        self.addCleanup(self.client.close)
        self.client.post("/api/auth/setup", json={"username": "admin", "password": "admin-passwort"})
        self.client.cookies.clear()
        self.env = patch.dict("os.environ", ENV)
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_page_creates_account_and_session(self):
        r = self.client.get("/", headers=ADMIN)
        self.assertEqual(r.json(), {"user": "torsten", "role": "admin"})
        self.assertIn(auth.COOKIE, r.cookies)
        # Folgeaufrufe der Oberfläche (API, ohne Kopfzeilen) laufen über die Sitzung
        self.assertEqual(self.client.get("/api/state").json(), {"user": "torsten"})
        u = db.one("SELECT * FROM users WHERE username='torsten'")
        self.assertEqual(u["sso"], 1)
        ev = db.one("SELECT * FROM audit_log ORDER BY id DESC LIMIT 1")
        self.assertEqual((ev["actor"], ev["action"]), ("torsten", "Konto aus dem Login-Portal angelegt"))

    def test_group_mapping_and_resync(self):
        self.assertEqual(self.client.get("/", headers=FAMILY).json()["role"], "read")
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/", headers={**FAMILY, "X-Authentik-Groups": "hl-family|authentik Admins"}).json()["role"], "admin")
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/", headers=FAMILY).json()["role"], "read")   # Entzug in Authentik wirkt

    def test_api_path_ignores_headers(self):
        # Auf /api/ läuft kein Forward-Auth (Ausnahme im Outpost) – Kopfzeilen dort könnten gefälscht sein
        self.assertEqual(self.client.get("/api/state", headers=ADMIN).status_code, 401)
        self.assertIsNone(db.one("SELECT id FROM users WHERE username='torsten'"))

    def test_untrusted_source_ignored(self):
        with patch.dict("os.environ", {"HOMEATLAS_SSO_PROXIES": "192.168.178.40"}):
            r = self.client.get("/", headers=ADMIN)
        self.assertEqual(r.status_code, 303)
        self.assertEqual(r.headers["location"], "/login")

    def test_disabled_without_config(self):
        with patch.dict("os.environ", {"HOMEATLAS_SSO_PROXIES": ""}):
            self.assertEqual(self.client.get("/", headers=ADMIN).status_code, 303)

    def test_local_account_keeps_role(self):
        db.x("INSERT INTO users(username,pw,role,created) VALUES('anna',?,'write',?)", (auth.hash_pw("x" * 12), db.now()))
        self.assertEqual(self.client.get("/", headers=FAMILY).json()["role"], "write")
        self.assertEqual(db.one("SELECT sso FROM users WHERE username='anna'")["sso"], 0)

    def test_login_page_redirects(self):
        r = self.client.get("/login", headers=ADMIN)
        self.assertEqual(r.status_code, 303)
        self.assertEqual(r.headers["location"], "/")
        self.assertIn(auth.COOKIE, r.cookies)

    def test_invalid_username_rejected(self):
        r = self.client.get("/", headers={"X-Authentik-Username": "x", "X-Authentik-Groups": ""})
        self.assertEqual(r.status_code, 303)

    def test_logout_points_to_outpost(self):
        self.client.get("/", headers=ADMIN)
        self.assertEqual(self.client.post("/api/auth/logout").json()["redirect"], "/outpost.goauthentik.io/sign_out")
        self.client.post("/api/auth/login", json={"username": "admin", "password": "admin-passwort"})
        self.assertNotIn("redirect", self.client.post("/api/auth/logout").json())

    def test_cannot_password_login_into_sso_account(self):
        self.client.get("/", headers=ADMIN)
        self.client.cookies.clear()
        self.assertEqual(self.client.post("/api/auth/login", json={"username": "torsten", "password": ""}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
