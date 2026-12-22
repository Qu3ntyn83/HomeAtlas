import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from app import audit, db, monitor, services
from tests import mock_services as mock


HOSTS, CNAMES = list(mock.STATE["hosts"]), list(mock.STATE["cnames"])


class ServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = mock.start(18781, 18782)

    @classmethod
    def tearDownClass(cls):
        for s in cls.servers:
            s.shutdown()
            s.server_close()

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
        mock.STATE.update(sudo=True, hosts=list(HOSTS), cnames=list(CNAMES))
        self.dock = db.insert("devices", {"name": "D-Dock-00", "ip": "192.168.178.40", "type": "vm", "status": "online"})
        self.immich = db.insert("devices", {"name": "immich", "type": "container", "parent_id": self.dock, "ports": [2283]})
        self.nas = db.insert("devices", {"name": "QNAP", "ip": "192.168.178.30", "type": "nas"})

    def integ(self, kind, cfg):
        i = db.insert("integrations", {"kind": kind, "config": cfg})
        return db.one("SELECT * FROM integrations WHERE id=?", (i,))

    def test_parsers(self):
        rows = services.pihole_parse(["192.168.1.2 a.lan b", "kaputt", "fd00::1 v6.lan"], ["x.lan,y.lan,a.lan,300", "nur-eins"])
        self.assertEqual([(r[0], r[1], r[2]) for r in rows],
                         [("a.lan", "A", "192.168.1.2"), ("b", "A", "192.168.1.2"), ("v6.lan", "AAAA", "fd00::1"),
                          ("x.lan", "CNAME", "a.lan"), ("y.lan", "CNAME", "a.lan")])
        routes = services.caddy_parse(mock.CADDY)
        self.assertEqual([(r["host"], r["upstreams"]) for r in routes],
                         [("immich.home.lan", ["192.168.178.40:2283"]), ("n8n.home.lan", ["localhost:5678"]),
                          ("auto.example.de", ["localhost:5678"]), ("paperless.home.lan", ["192.168.178.20:8000"])])
        self.assertEqual(services.caddy_parse({}), [])

    def test_pihole_sync_logs_out(self):
        mock.STATE["log"].clear()
        self.assertEqual(services.sync_pihole(self.integ("pihole", {"host": "127.0.0.1", "port": "18781", "password": "app-passwort"})), "7 lokale Namen")
        self.assertEqual(mock.STATE["log"], ["login", "logout"])
        self.assertFalse(mock.STATE["sessions"])
        with self.assertRaisesRegex(RuntimeError, "App-Passwort"):
            services.sync_pihole(self.integ("pihole", {"host": "127.0.0.1", "port": "18781", "password": "falsch"}))

    def test_chain(self):
        services.sync_pihole(self.integ("pihole", {"host": "127.0.0.1", "port": "18781", "password": "app-passwort"}))
        days = {"immich.home.lan": 60, "n8n.home.lan": 5}
        st = services.sync_caddy(self.integ("caddy", {"host": "127.0.0.1", "port": "18782", "proxy": "192.168.178.40"}),
                                 cert=lambda ip, name: {"cert_days": days.get(name, 80), "cert_until": 1.0, "cert_issuer": "Test"})
        self.assertIn("4 Routen", st)
        services.sync_cloudflare(self.integ("cloudflare", {"token": "t"}), get=lambda path: (
            {"result": [{"id": "z1", "name": "example.de"}]} if path.startswith("/zones?") else
            {"result": [{"name": "auto.example.de", "type": "CNAME", "content": "tunnel.example.net", "proxied": True},
                        {"name": "example.de", "type": "MX", "content": "mail"}], "result_info": {"total_pages": 1}}))
        o = services.overview()
        by = {s["host"]: s for s in o["services"]}
        self.assertEqual(by["immich.home.lan"]["device_id"], self.immich)          # Container mit dem Port, nicht der Host
        self.assertEqual(by["n8n.home.lan"]["device_id"], self.dock)               # localhost = der Proxy-Host
        self.assertEqual([n["name"] for n in by["immich.home.lan"]["internal"]], ["immich.home.lan"])
        self.assertEqual(by["immich.home.lan"]["notes"], [])
        self.assertIn("läuft in 5 Tagen ab", " ".join(by["n8n.home.lan"]["notes"]))
        self.assertIn("Kein interner DNS-Eintrag", " ".join(by["paperless.home.lan"]["notes"]))
        self.assertTrue(by["auto.example.de"]["external"][0]["proxied"])
        rest = {n["name"]: n for n in o["names"]}
        self.assertIn("keine Route", rest["alt.home.lan"]["note"])
        self.assertEqual(rest["nas.home.lan"]["device_id"], self.nas)
        self.assertIn("kein Gerät", rest["geist.home.lan"]["note"])
        self.assertEqual(rest["fotos.home.lan"]["target"], "192.168.178.40")       # CNAME aufgelöst
        self.assertTrue(any(f.startswith("alt.home.lan") for f in o["findings"]))

    def test_user_changes_survive_sync(self):
        c = self.integ("caddy", {"host": "127.0.0.1", "port": "18782", "proxy": "192.168.178.40"})
        services.sync_caddy(c, cert=lambda *a: None)
        s = db.one("SELECT * FROM services WHERE host='immich.home.lan'")
        db.x("UPDATE services SET name='Fotos', device_id=? WHERE id=?", (self.nas, s["id"]))
        services.sync_caddy(c, cert=lambda *a: None)
        s = db.one("SELECT * FROM services WHERE host='immich.home.lan'")
        self.assertEqual((s["name"], s["device_id"]), ("Fotos", self.nas))
        self.assertEqual(db.one("SELECT count(*) c FROM services")["c"], 4)

    def test_delete_device_keeps_service(self):
        services.sync_caddy(self.integ("caddy", {"host": "127.0.0.1", "port": "18782", "proxy": "192.168.178.40"}), cert=lambda *a: None)
        db.delete_device(self.dock)
        self.assertIsNone(db.one("SELECT device_id FROM services WHERE host='immich.home.lan'")["device_id"])


    def ctr(self, name, image, ports, pmap):
        return db.insert("devices", {"name": name, "type": "container", "parent_id": self.dock, "integration_id": 77, "ports": ports,
                                     "meta": {"image": image, "portmap": pmap}})

    def test_app_recognition(self):
        for image, want in (("ghcr.io/immich-app/immich-server:release", "Immich"), ("n8nio/n8n", "n8n"), ("lscr.io/linuxserver/sonarr:latest", "Sonarr"),
                            ("ghcr.io/paperless-ngx/paperless-ngx:2.4", "Paperless-ngx"), ("vaultwarden/server:latest", "Vaultwarden"),
                            ("ghcr.io/immich-app/immich-machine-learning:release", None), ("ghcr.io/immich-app/postgres:14", None), ("complexapp", None),
                            ("registry:5000/eigenes/tool:1", None), ("postgres:16", None), ("redis", None), ("", None)):
            a = services.app_for(image)
            self.assertEqual(a and a[1], want, image)

    def test_services_from_docker(self):
        imm = db.one("SELECT * FROM devices WHERE id=?", (self.immich,))
        db.update("devices", self.immich, {"integration_id": 77, "meta": {"image": "ghcr.io/immich-app/immich-server:release", "portmap": {"2283": 2283}}})
        n8n = self.ctr("n8n", "n8nio/n8n:latest", [15678], {"5678": 15678})
        self.ctr("postgres", "postgres:16", [], {})                                  # Datenbank: kein Dienst
        self.ctr("eigenes", "registry.lan/eigenes:1", [9000], {"80": 9000})          # unbekannt: nur als Vorschlag
        self.assertEqual(services.services_from_docker(77), 2)
        by = {s["name"]: s for s in db.q("SELECT * FROM services")}
        self.assertEqual((by["Immich"]["url"], by["Immich"]["device_id"], by["Immich"]["icon"]), ("http://192.168.178.40:2283", self.immich, "immich"))
        self.assertEqual(by["n8n"]["url"], "http://192.168.178.40:15678")            # der veröffentlichte Port, nicht der im Container
        self.assertEqual(services.services_from_docker(77), 0)                       # zweiter Lauf legt nichts doppelt an
        self.assertEqual([c["device"] for c in services.candidates()], ["eigenes"])
        self.assertEqual(services.post_from_devices({"ids": [db.one("SELECT id FROM devices WHERE name='eigenes'")["id"]]})["created"], 1)
        self.assertEqual(services.candidates(), [])
        db.update("devices", n8n, {"ports": [25678], "meta": {"image": "n8nio/n8n:latest", "portmap": {"5678": 25678}}})
        services.services_from_docker(77)                                            # Port umgezogen: Adresse zieht nach
        self.assertEqual(db.one("SELECT url FROM services WHERE name='n8n'")["url"], "http://192.168.178.40:25678")
        services.del_service(by["Immich"]["id"])
        self.assertEqual(services.services_from_docker(77), 0)                       # gelöscht bleibt gelöscht
        self.assertIsNotNone(imm)

    def test_docker_sync_creates_service(self):
        """Der ganze Weg: Docker meldet einen Immich-Container, nach dem Abgleich gibt es den Dienst mit dem veröffentlichten Port."""
        from app import connectors
        from app.connectors import docker as dk
        cts = [{"Names": ["/immich_server"], "Image": "ghcr.io/immich-app/immich-server:release", "ImageID": "sha256:a", "State": "running", "Status": "Up",
                "Ports": [{"PrivatePort": 2283, "PublicPort": 2283, "Type": "tcp"}], "Labels": {}, "HostConfig": {"NetworkMode": "immich_default"}},
               {"Names": ["/immich_machine_learning"], "Image": "ghcr.io/immich-app/immich-machine-learning:release", "ImageID": "sha256:b", "State": "running",
                "Status": "Up", "Ports": [], "Labels": {}, "HostConfig": {"NetworkMode": "immich_default"}},
               {"Names": ["/n8n"], "Image": "n8nio/n8n", "ImageID": "sha256:c", "State": "running", "Status": "Up", "Ports": [], "Labels": {},
                "HostConfig": {"NetworkMode": "host"}}]
        old = dk._unix_get
        dk._unix_get = lambda sock, path: {"/info": {"Name": "d-dock-00"}, "/images/json": []}.get(path, cts)
        try:
            integ = self.integ("docker", {"url": ""})
            db.update("integrations", integ["id"], {"device_id": self.dock})
            status = connectors.SYNC["docker"](db.one("SELECT * FROM integrations WHERE id=?", (integ["id"],)))
        finally:
            dk._unix_get = old
        self.assertIn("2 neue Dienste", status)
        got = {s["name"]: s["url"] for s in db.q("SELECT * FROM services WHERE source='docker'")}
        self.assertEqual(got, {"Immich": "http://192.168.178.40:2283", "n8n": "http://192.168.178.40:5678"})   # n8n im Host-Netz: Port der Anwendung

    def test_caddy_route_joins_docker_service(self):
        db.update("devices", self.immich, {"integration_id": 77, "meta": {"image": "ghcr.io/immich-app/immich-server:release", "portmap": {"2283": 2283}}})
        services.services_from_docker(77)
        services.sync_caddy(self.integ("caddy", {"host": "127.0.0.1", "port": "18782", "proxy": "192.168.178.40"}), cert=lambda *a: None)
        rows = db.q("SELECT * FROM services WHERE device_id=?", (self.immich,))
        self.assertEqual(len(rows), 1)                                               # ein Dienst, nicht zwei
        self.assertEqual((rows[0]["name"], rows[0]["host"], rows[0]["url"], rows[0]["source"]), ("Immich", "immich.home.lan", "https://immich.home.lan", "caddy"))
        services.del_service(rows[0]["id"])
        services.sync_caddy(db.one("SELECT * FROM integrations WHERE kind='caddy'"), cert=lambda *a: None)
        self.assertIsNone(db.one("SELECT id FROM services WHERE host='immich.home.lan'"))   # auch Caddy legt ihn nicht wieder an

    def pi(self, write=True):
        i = self.integ("pihole", {"host": "127.0.0.1", "port": "18781", "password": "app-passwort", "write": "1" if write else ""})
        services.sync_pihole(i)
        return i

    def test_pihole_write_and_audit(self):
        self.pi()
        services.pihole_write("add", "A", "Neu.Home.LAN", "192.168.178.40")
        self.assertIn("192.168.178.40 neu.home.lan", mock.STATE["hosts"])
        self.assertTrue(db.one("SELECT id FROM names WHERE name='neu.home.lan'"))            # gleich neu eingelesen
        with self.assertRaisesRegex(HTTPException, "schon"):
            services.pihole_write("add", "A", "neu.home.lan", "192.168.178.41")
        services.pihole_write("add", "CNAME", "alias.home.lan", "neu.home.lan")
        self.assertIn("alias.home.lan,neu.home.lan", mock.STATE["cnames"])
        services.pihole_write("del", "A", "neu.home.lan", "")
        self.assertNotIn("192.168.178.40 neu.home.lan", mock.STATE["hosts"])
        with self.assertRaisesRegex(HTTPException, "mehrere Namen"):                         # 'IP nas.home.lan nas' bleibt unangetastet
            services.pihole_write("del", "A", "nas.home.lan", "")
        for bad in (("add", "A", "kein name", "1.2.3.4"), ("add", "A", "x.lan", "keine-ip"), ("add", "MX", "x.lan", "1.2.3.4")):
            with self.assertRaises(HTTPException):
                services.pihole_write(*bad)
        log = [(e["action"], e["ok"]) for e in audit.get_audit()["events"]]
        self.assertEqual(log, [("DNS-Eintrag löschen", 1), ("DNS-Eintrag anlegen", 1), ("DNS-Eintrag anlegen", 1)])
        self.assertFalse(mock.STATE["sessions"])                                             # jede Sitzung wieder abgemeldet

    def test_write_needs_permission(self):
        self.pi(write=False)
        with self.assertRaisesRegex(HTTPException, "nicht erlaubt"):
            services.pihole_write("add", "A", "x.home.lan", "192.168.178.40")
        self.assertNotIn("192.168.178.40 x.home.lan", mock.STATE["hosts"])

    def test_refused_by_pihole_is_logged(self):
        self.pi()
        mock.STATE["sudo"] = False
        with self.assertRaisesRegex(HTTPException, "app_sudo"):
            services.pihole_write("add", "A", "x.home.lan", "192.168.178.40")
        e = audit.get_audit()["events"][0]
        self.assertEqual((e["ok"], "app_sudo" in e["error"]), (0, True))

    def test_publish(self):
        self.pi()
        services.sync_caddy(self.integ("caddy", {"host": "127.0.0.1", "port": "18782", "proxy": "192.168.178.40"}), cert=lambda *a: None)
        r = services.publish({"host": "Wiki.home.lan", "device_id": self.nas, "port": 8080, "dns": "1"})
        self.assertEqual(r["caddy_block"], "wiki.home.lan {\n\treverse_proxy 192.168.178.30:8080\n}\n")
        self.assertIn("192.168.178.40 wiki.home.lan", mock.STATE["hosts"])                   # DNS zeigt auf den Proxy, nicht auf das Gerät
        self.assertEqual(db.one("SELECT device_id FROM services WHERE host='wiki.home.lan'")["device_id"], self.nas)
        r = services.publish({"host": "bilder.home.lan", "device_id": self.immich, "port": 2283})   # Container: Adresse des Hosts = Proxy
        self.assertIn("reverse_proxy localhost:2283", r["caddy_block"])
        self.assertNotIn("192.168.178.40 bilder.home.lan", mock.STATE["hosts"])              # ohne Haken kein DNS-Eintrag
        with self.assertRaises(HTTPException):
            services.publish({"host": "ohne-punkt", "device_id": self.nas, "port": 80})


if __name__ == "__main__":
    unittest.main()
