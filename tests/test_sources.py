import datetime
import io
import tempfile
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from app import connectors, db, monitor, reports, sources, tasks

DEBIAN = [{"cycle": "13", "eol": "2030-06-30", "latest": "13.8"}, {"cycle": "11", "eol": "2024-08-14", "latest": "11.11"},
          {"cycle": "12", "eol": (datetime.date.today() + datetime.timedelta(days=30)).isoformat(), "latest": "12.15"}]


class SourceTests(unittest.TestCase):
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

    def test_eol_match(self):
        for text, want in (("Debian GNU/Linux 12 (bookworm)", ("debian", "12")), ("Ubuntu 24.04.1 LTS", ("ubuntu", "24.04")),
                           ("Debian GNU/Linux 12 (bookworm) · pve-manager/8.2", ("proxmox-ve", "8")),
                           ("Microsoft Windows Server 2019 Standard (10.0.17763)", ("windows-server", "2019")),
                           ("Microsoft Windows 11 Pro (10.0.26100)", ("windows", "11-24h2-w")),
                           ("Microsoft Windows 11 Enterprise (10.0.22631)", ("windows", "11-23h2-e")),
                           ("Alpine Linux v3.20", ("alpine", "3.20")), ("QTS 5.2.0", None), ("", None)):
            self.assertEqual(sources.eol_match(text), want, text)

    def test_endoflife_run(self):
        old = db.insert("devices", {"name": "alt", "type": "server", "os": "Debian GNU/Linux 11 (bullseye)"})
        soon = db.insert("devices", {"name": "bald", "type": "server", "os": "Debian GNU/Linux 12 (bookworm)"})
        ok = db.insert("devices", {"name": "neu", "type": "server", "os": "Debian GNU/Linux 13 (trixie)"})
        calls = []
        self.assertIn("3 Systeme", sources.run_endoflife(lambda p: calls.append(p) or DEBIAN))
        self.assertEqual(calls, ["debian"])                                    # ein Abruf je Produkt
        rows = {r["id"]: r for r in reports.patchstate()["rows"]}
        self.assertEqual((rows[old]["level"], rows[soon]["level"], rows[ok]["level"]), ("bad", "warn", "ok"))
        self.assertIn("bekommt keine Updates mehr", rows[old]["problems"][0]["text"])
        self.assertIn("Betriebssystem ablösen: alt", [t["title"] for t in tasks.derived()])

        def boom(p):
            raise OSError("kein Netz")
        self.assertIn("Fehler", sources.run_endoflife(boom))
        self.assertTrue(db.one("SELECT meta FROM devices WHERE id=?", (old,))["meta"]["eol"]["ended"])   # alter Stand bleibt

    def test_parse_image(self):
        for ref, want in (("nginx", ("registry-1.docker.io", "library/nginx", "latest")),
                          ("ghcr.io/immich-app/immich-server:release", ("ghcr.io", "immich-app/immich-server", "release")),
                          ("linuxserver/sonarr:4.0", ("registry-1.docker.io", "linuxserver/sonarr", "4.0")),
                          ("localhost:5000/app:1", ("localhost:5000", "app", "1")), ("docker.io/library/redis:7", ("registry-1.docker.io", "library/redis", "7")),
                          ("nginx@sha256:abc", None), ("sha256:abc", None), ("", None)):
            self.assertEqual(sources.parse_image(ref), want, ref)

    def test_remote_digest_token_flow(self):
        seen = []

        class Resp(io.BytesIO):
            headers = {"Docker-Content-Digest": "sha256:neu"}
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def opener(req, timeout=0):
            seen.append((req.get_method(), req.full_url, req.get_header("Authorization")))
            if "/manifests/" in req.full_url and not req.get_header("Authorization"):
                raise urllib.error.HTTPError(req.full_url, 401, "x", {"WWW-Authenticate": 'Bearer realm="https://auth.example/token",service="reg",scope="repository:library/nginx:pull"'}, None)
            return Resp(b'{"token": "abc"}')
        self.assertEqual(sources.remote_digest("registry-1.docker.io", "library/nginx", "latest", opener), "sha256:neu")
        self.assertEqual(seen[1][1], "https://auth.example/token?service=reg&scope=repository%3Alibrary%2Fnginx%3Apull")
        self.assertEqual(seen[2], ("HEAD", "https://registry-1.docker.io/v2/library/nginx/manifests/latest", "Bearer abc"))

    def test_registry_run(self):
        host = db.insert("devices", {"name": "dock", "type": "server"})
        a = db.insert("devices", {"name": "nginx", "type": "container", "parent_id": host, "meta": {"image": "nginx:1.27", "digests": ["sha256:alt"]}})
        b = db.insert("devices", {"name": "redis", "type": "container", "parent_id": host, "meta": {"image": "redis:7", "digests": ["sha256:gleich"]}})
        db.insert("devices", {"name": "eigen", "type": "container", "parent_id": host, "meta": {"image": "meinbuild:dev", "digests": []}})
        res = sources.run_registry(lambda reg, repo, tag: {"library/nginx": "sha256:neu", "library/redis": "sha256:gleich"}[repo])
        self.assertEqual(res, "2 Container geprüft, 1 mit neuerem Image")
        ua = db.one("SELECT meta FROM devices WHERE id=?", (a,))["meta"]["updates"][0]
        self.assertEqual((ua["available"], ua["title"], ua["latest"]), (True, "Image nginx:1.27", "neu"))
        self.assertFalse(db.one("SELECT meta FROM devices WHERE id=?", (b,))["meta"]["updates"][0]["available"])

    def test_switch_and_status(self):
        self.assertFalse(sources.enabled("src_endoflife"))                      # ab Werk aus
        sources.tick()                                                          # darf dann nichts abrufen
        self.assertIsNone(sources.status()["src_endoflife"]["last"])

    def test_qnap_firmware_parse(self):
        x = lambda v: ET.fromstring(f"<QDocRoot><func><ownContent><newVersion>{v}</newVersion></ownContent></func></QDocRoot>")  # noqa: E731
        self.assertEqual(connectors.qnap_firmware_parse(x("5.2.1.2930")), "5.2.1.2930")
        self.assertEqual(connectors.qnap_firmware_parse(x("none")), "")
        self.assertIsNone(connectors.qnap_firmware_parse(ET.fromstring("<QDocRoot/>")))


if __name__ == "__main__":
    unittest.main()
