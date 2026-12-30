import gzip
import io
import tarfile
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import pytest

from app import audit, db, flows, geo, monitor, reports

NOW = 1_800_000_000.0           # glatte Stunde


def state(sid, src, dst, dport, size, direction="in", proto="tcp", nat=None):
    return {"id": sid, "src_addr": src, "src_port": "50000", "dst_addr": dst, "dst_port": str(dport), "proto": proto, "direction": direction,
            "nat_addr": nat, "bytes": [size // 2, size - size // 2], "state": "ESTABLISHED:ESTABLISHED"}


GEO = {"140.82.121.4": {"cc": "DE", "asn": 36459, "org": "GitHub, Inc."}, "140.82.121.5": {"cc": "DE", "asn": 36459, "org": "GitHub, Inc."},
       "1.1.1.1": {"cc": "US", "asn": 13335, "org": "Cloudflare, Inc."}, "101.32.0.9": {"cc": "SG", "asn": 132203, "org": "Tencent"},
       "84.17.1.1": {"cc": "DE"}}


class Base(unittest.TestCase):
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
        flows.init()
        flows._prev.clear()
        flows._owners.clear()
        flows.LIVE.update(at=0, conns=[], error="", source=None, home=None, states=0, ok=0, interval=60)
        geo._close()
        geo.STATUS.update(error="", running=False)
        geo.STATUS.pop("tried", None)
        db.x("INSERT OR REPLACE INTO settings(key,value) VALUES('flows_enabled','1')")
        self.host = db.insert("devices", {"name": "D-Dock-03", "ip": "192.168.1.43", "type": "server", "status": "online"})
        self.radarr = db.insert("devices", {"name": "radarr", "type": "container", "parent_id": self.host})
        self.nas = db.insert("devices", {"name": "NAS", "ip": "192.168.1.30", "type": "nas", "meta": {"addrs": [{"ip": "192.168.1.31"}]}})
        self.phone = db.insert("devices", {"name": "Handy", "ip": "192.168.1.90", "type": "smartphone"})
        self.guest = db.insert("devices", {"name": "Gastserver", "ip": "192.168.1.99", "type": "server", "guest": 1})


class FlowTests(Base):
    def setUp(self):
        super().setUp()
        p = patch.object(geo, "lookup", lambda ip: GEO.get(ip, {}))
        p.start()
        self.addCleanup(p.stop)

    def poll(self, rows, at):
        return flows.poll(at, fetch=lambda: rows)

    def test_only_servers_only_internet_and_one_side_of_each_connection(self):
        rows = [state("a/1", "192.168.1.43", "140.82.121.4", 443, 1000),
                state("a/2", "84.17.1.1", "140.82.121.4", 443, 1000, direction="out", nat="192.168.1.43"),   # dieselbe Verbindung am WAN
                state("b/1", "192.168.1.31", "1.1.1.1", 53, 200, proto="udp"),                               # zweite Adresse des NAS
                state("c/1", "192.168.1.90", "1.1.1.1", 443, 500),                                           # Handy: nicht erfasst
                state("d/1", "192.168.1.99", "1.1.1.1", 443, 500),                                           # Gast
                state("e/1", "192.168.1.43", "192.168.1.30", 445, 9000),                                     # intern
                state("f/1", "101.32.0.9", "192.168.1.43", 22, 100)]                                         # eingehend von außen
        self.assertEqual(self.poll(rows, NOW), 2)
        v = flows.view("live", now=NOW + 5)
        self.assertEqual({(g["name"], g["dests"][0]["org"], g["dests"][0]["dport"]) for g in v["groups"]},
                         {("D-Dock-03", "GitHub, Inc.", 443), ("NAS", "Cloudflare, Inc.", 53)})
        self.assertEqual(v["status"]["home"], "DE")                                                          # aus der WAN-Adresse
        self.assertEqual({c["cc"] for c in v["countries"]}, {"DE", "US"})

    def test_bytes_are_deltas_and_first_poll_does_not_count_old_traffic(self):
        self.poll([state("a/1", "192.168.1.43", "140.82.121.4", 443, 5000)], NOW)
        self.poll([state("a/1", "192.168.1.43", "140.82.121.4", 443, 5600), state("a/9", "192.168.1.43", "140.82.121.5", 443, 300)], NOW + 60)
        self.poll([state("a/9", "192.168.1.43", "140.82.121.5", 443, 300)], NOW + 120)
        r = db.q("SELECT dst, bytes, conns FROM flows ORDER BY dst")
        self.assertEqual([(x["dst"], x["bytes"], x["conns"]) for x in r], [("140.82.121.4", 600, 1), ("140.82.121.5", 300, 1)])
        v = flows.view("24h", now=NOW + 200)
        d = v["groups"][0]["dests"]
        self.assertEqual((len(d), d[0]["ip_count"], d[0]["bytes"], d[0]["org"]), (1, 2, 900, "GitHub, Inc."))   # zwei Adressen eines Betreibers: eine Zeile
        live = flows.view("live", now=NOW + 125)["groups"][0]
        self.assertEqual((live["rate"], len(live["dests"])), (0, 1))

    def test_reporter_assigns_connections_to_container(self):
        self.poll([state("a/1", "192.168.1.43", "140.82.121.4", 443, 100), state("a/2", "192.168.1.43", "1.1.1.1", 443, 100)], NOW)
        self.poll([state("a/1", "192.168.1.43", "140.82.121.4", 443, 900), state("a/2", "192.168.1.43", "1.1.1.1", 443, 400)], NOW + 60)
        rep = reports.normalize({"host": "d-dock-03", "ips": ["192.168.1.43"], "now": NOW + 70, "conns": [
            {"c": "radarr", "dst": "140.82.121.4", "dport": 443, "proto": "tcp"}, {"c": "unbekannt", "dst": "1.1.1.1", "dport": 443, "proto": "tcp"},
            {"c": "radarr", "dst": "10.0.0.5", "dport": 80, "proto": "tcp"}]}, NOW + 70)
        self.assertEqual(flows.from_report(db.one("SELECT * FROM devices WHERE id=?", (self.host,)), rep["conns"], NOW + 70), 2)
        rows = {(x["device_id"], x["owner"]): x["bytes"] for x in db.q("SELECT device_id, owner, bytes FROM flows")}
        self.assertEqual(rows, {(self.radarr, ""): 800, (self.host, "unbekannt"): 300})                   # dokumentierter Container wird zum Gerät
        self.poll([state("a/1", "192.168.1.43", "140.82.121.4", 443, 1000)], NOW + 120)                    # die nächste Abfrage ordnet gleich richtig zu
        g = {(x["name"], x["owner"]): x for x in flows.view("live", now=NOW + 121)["groups"]}
        self.assertEqual(list(g), [("radarr", "")])
        self.assertEqual(g[("radarr", "")]["host"], "D-Dock-03")
        self.assertEqual(db.one("SELECT bytes FROM flows WHERE device_id=?", (self.radarr,))["bytes"], 900)

    def test_reporter_alone_is_a_source_without_firewall(self):
        dev = db.one("SELECT * FROM devices WHERE id=?", (self.host,))
        flows.from_report(dev, [{"c": "radarr", "dst": "140.82.121.4", "dport": 443, "proto": "tcp", "bytes": 0}], NOW)
        v = flows.view("live", now=NOW + 30)
        self.assertEqual([(g["name"], g["dests"][0]["cc"]) for g in v["groups"]], [("radarr", "DE")])
        self.assertEqual(flows.view("live", now=NOW + 2000)["groups"], [])                                 # ohne neue Meldung veraltet die Anzeige
        self.assertEqual(db.one("SELECT count(*) n FROM flows")["n"], 1)
        db.x("UPDATE settings SET value='0' WHERE key='flows_enabled'")
        self.assertEqual(flows.from_report(dev, [{"c": "radarr", "dst": "1.1.1.1", "dport": 443, "proto": "tcp"}], NOW + 60), 0)   # ausgeschaltet: nichts

    def test_new_country_needs_a_baseline(self):
        self.poll([state("a/1", "192.168.1.43", "140.82.121.4", 443, 100)], NOW)
        self.assertFalse(flows.view("live", now=NOW + 1)["groups"][0]["new"])                               # am Anfang ist nichts „neu“
        t = NOW + 3 * 86400
        self.poll([state("a/1", "192.168.1.43", "140.82.121.4", 443, 100), state("z/1", "192.168.1.43", "101.32.0.9", 443, 50)], t)
        v = flows.view("live", now=t + 1)
        self.assertEqual([(d["cc"], d["new"]) for d in v["groups"][0]["dests"]], [("SG", True), ("DE", False)])
        self.assertEqual({c["cc"]: c["new"] for c in v["countries"]}, {"SG": True, "DE": False})
        self.poll([state("z/1", "192.168.1.43", "101.32.0.9", 443, 50)], t + 2 * 86400)
        self.assertFalse(flows.view("live", now=t + 2 * 86400 + 1)["groups"][0]["new"])                    # nach einem Tag nicht mehr

    def test_history_filter_timeline_compaction_and_retention(self):
        for i in range(4):
            self.poll([state(f"a/{i}", "192.168.1.43", "140.82.121.4", 443, 1000 * (i + 1)), state(f"b/{i}", "192.168.1.30", "1.1.1.1", 443, 10)], NOW + i * 3600)
        v = flows.view("24h", cc="US", now=NOW + 4 * 3600)
        self.assertEqual([g["name"] for g in v["groups"]], ["NAS"])
        self.assertEqual(len(v["countries"]), 2)                                                            # die Karte zeigt weiter alle Länder
        tl = flows.timeline("24h", now=NOW + 4 * 3600)
        self.assertEqual(len(tl), 24)
        self.assertEqual([b["bytes"] for b in tl if b["bytes"]], [2010, 3010, 4010])                        # die erste Abfrage zählt alte Bytes nicht
        one = flows.view("24h", frm=NOW + 2 * 3600, to=NOW + 3 * 3600, now=NOW + 4 * 3600)
        self.assertEqual(sum(g["bytes"] for g in one["groups"]), 3010)                                      # eine Stunde herausgegriffen
        self.assertEqual(flows.view("24h", device_id=self.nas, now=NOW + 4 * 3600)["groups"][0]["bytes"], 30)
        flows.compact(NOW + 10 * 86400)
        rows = db.q("SELECT res, bytes, conns FROM flows WHERE device_id=?", (self.host,))
        self.assertEqual([(r["res"], r["bytes"], r["conns"]) for r in rows], [(1, 9000, 4)])               # Stunden zu einem Tag
        self.assertEqual(sum(g["bytes"] for g in flows.view("30d", now=NOW + 10 * 86400)["groups"]), 9030)
        flows.compact(NOW + 200 * 86400)
        self.assertEqual(db.one("SELECT count(*) n FROM flows")["n"], 0)

    def test_firewall_error_is_reported_and_nothing_breaks(self):
        def boom():
            raise RuntimeError("OPNsense: Zeitüberschreitung")
        self.assertIsNone(flows.poll(NOW, fetch=boom))
        self.assertEqual(flows.view("live", now=NOW)["status"]["error"], "OPNsense: Zeitüberschreitung")
        self.assertEqual(flows.parse_states([None, {"src_addr": "192.168.1.43", "dst_addr": "kaputt"}, {"src_addr": "192.168.1.43", "dst_addr": "1.1.1.1",
                                             "dst_port": "x", "bytes": "n"}], {"192.168.1.43": 1})[0], {(1, "1.1.1.1", 0, ""): {"bytes": {"192.168.1.43:None>1.1.1.1:x": 0}, "age": 0}})


def mmdb(records):
    w = pytest.importorskip("mmdb_writer")
    from netaddr import IPSet
    out = w.MMDBWriter(4)
    for net, rec in records:
        out.insert_network(IPSet([net]), rec)
    f = io.BytesIO()
    path = Path(tempfile.mkdtemp()) / "x.mmdb"
    out.to_db_file(str(path))
    f.write(path.read_bytes())
    return f.getvalue()


class GeoTests(Base):
    def blobs(self):
        return (mmdb([("140.82.112.0/20", {"country": {"iso_code": "DE"}})]),
                mmdb([("140.82.112.0/20", {"autonomous_system_number": 36459, "autonomous_system_organization": "GitHub, Inc."})]))

    def test_dbip_download_lookup_and_fallback_to_last_month(self):
        country, asn = self.blobs()
        asked = []

        def fetch(url, auth=None):
            asked.append((url, auth))
            if "2027-01" in url:                                                                            # Monatsanfang: neue Datei noch nicht da
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            return gzip.compress(country if "country" in url else asn)

        with patch("time.time", return_value=1798761600.0 + 86400 * 2):                                    # 2. Januar 2027
            self.assertIn("DB-IP", geo.download(fetch))
        self.assertEqual([u.rsplit("/", 1)[1] for u, _ in asked], ["dbip-country-lite-2027-01.mmdb.gz", "dbip-country-lite-2026-12.mmdb.gz",
                                                                    "dbip-asn-lite-2027-01.mmdb.gz", "dbip-asn-lite-2026-12.mmdb.gz"])
        self.assertTrue(all(a is None for _, a in asked))
        self.assertEqual(geo.lookup("140.82.121.4"), {"cc": "DE", "asn": 36459, "org": "GitHub, Inc."})
        self.assertEqual(geo.lookup("9.9.9.9"), {})
        st = geo.status()
        self.assertEqual((st["ready"], st["loaded_source"], st["credit"]["url"]), (True, "dbip", "https://db-ip.com"))

    def test_maxmind_needs_key_sends_auth_and_reads_tarball(self):
        country, asn = self.blobs()
        db.x("INSERT OR REPLACE INTO settings(key,value) VALUES('geo_source','maxmind')")
        with self.assertRaisesRegex(RuntimeError, "Lizenzschlüssel"):
            geo.download(lambda *a: b"")
        r = flows.post_config({"source": "maxmind", "account": "123456", "key": "geheim", "enabled": False})
        self.assertEqual((r["geo"]["account"], r["geo"]["has_key"]), ("123456", True))
        self.assertTrue(db.setting("geo_mm_key").startswith("enc1:"))                                       # verschlüsselt abgelegt
        self.assertNotIn("geheim", str(r))

        def tar(blob):
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as t:
                info = tarfile.TarInfo("GeoLite2_20261229/GeoLite2.mmdb")
                info.size = len(blob)
                t.addfile(info, io.BytesIO(blob))
            return buf.getvalue()

        seen = []

        def fetch(url, auth=None):
            seen.append(auth)
            return tar(country if "Country" in url else asn)

        geo.download(fetch)
        self.assertTrue(all(a and a.startswith("Basic ") for a in seen))
        self.assertEqual(geo.lookup("140.82.121.4")["org"], "GitHub, Inc.")
        self.assertEqual(geo.status()["credit"]["url"], "https://www.maxmind.com")
        flows.post_config({"key": ""})                                                                      # leeres Feld behält den Schlüssel
        self.assertTrue(geo.config()["key"] == "geheim")

    def test_garbage_is_rejected_and_refresh_reports_the_error(self):
        with self.assertRaisesRegex(RuntimeError, "keine MMDB"):
            geo.download(lambda url, auth=None: gzip.compress(b"<html>Fehler</html>"))
        self.assertIsNone(geo.refresh(force=True, fetch=lambda url, auth=None: (_ for _ in ()).throw(OSError("kein Netz"))))
        self.assertIn("kein Netz", geo.status()["error"])
        self.assertFalse(geo.status()["ready"])
        self.assertEqual(geo.lookup("1.1.1.1"), {})

    def test_public_addresses(self):
        self.assertEqual([geo.public(x) for x in ("1.1.1.1", "192.168.1.1", "10.0.0.1", "100.64.0.1", "224.0.0.251", "fe80::1", "2a00:1450::1", "kaputt", "")],
                         [True, False, False, False, False, False, True, False, False])
