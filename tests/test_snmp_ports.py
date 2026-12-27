import unittest

from app import connectors
from app.connectors import snmp


def ifaces():
    return [{"idx": 1, "name": "Gi1/0/1", "alias": "Uplink", "up": True, "speed": "1G", "neighbor": "core"},
            {"idx": 2, "name": "Gi1/0/2", "alias": "", "up": True, "speed": "1G"},
            {"idx": 3, "name": "Gi1/0/3", "alias": "", "up": False, "speed": "1G"}]


class PortStatTests(unittest.TestCase):
    def test_rates_errors_util_link_and_poe(self):
        w1 = {"in": {"1": "1000", "2": "0", "3": "0"}, "out": {"1": "0", "2": "0", "3": "0"}, "ein": {"1": "5", "2": "0"}, "eout": {},
              "admin": {"1": "1", "2": "up(1)", "3": "2"}}
        i1, s1, p1, poe = snmp.port_stats(w1, ifaces(), None, 1000, {"Gi1/0/2": "NAS"})
        self.assertEqual((p1, poe, "in_bps" in i1[0]), ([], None, False))              # erster Abgleich: nur Zähler merken
        self.assertEqual((i1[1]["admin"], i1[2]["admin"]), (True, False))
        # 900 Sekunden später: Port 1 mit 115 MB/s eingehend und 150 neuen Fehlern, Port 2 hat den Link verloren
        cur = ifaces()
        cur[1]["up"] = False
        w2 = {"in": {"1": str(1000 + 115_000_000 * 900), "2": "0"}, "out": {"1": "9000", "2": "0"}, "ein": {"1": "155"}, "eout": {},
              "admin": {"1": "1", "2": "1", "3": "2"}, "poe": {"1.1": "3", "1.2": "2"},
              "poe_budget": {"1": "370"}, "poe_used": {"1": "340 Watts"}}
        i2, s2, p2, poe = snmp.port_stats(w2, cur, s1, 1900, {"Gi1/0/2": "NAS"})
        self.assertEqual((i2[0]["in_bps"], i2[0]["out_bps"], i2[0]["err"], i2[0]["util"]), (920_000_000, 80, 150, 92.0))
        self.assertEqual((i2[0]["poe"], i2[1]["poe"]), (True, False))
        self.assertEqual({k: lvl for k, lvl, _ in p2}, {"port:err:Gi1/0/1": "warn", "port:util:Gi1/0/1": "warn", "port:down:Gi1/0/2": "bad", "port:poe": "warn"})
        self.assertIn("zu core", p2[0][2])
        self.assertIn("zu NAS hat keinen Link mehr", [t for k, _, t in p2 if k.startswith("port:down")][0])
        self.assertEqual(poe, {"budget_w": 370, "used_w": 340, "pct": 92})
        # nächster Abgleich: Link weiter weg → Problem bleibt; abgeschalteter Port 3 und Port ohne Doku melden nie
        i3, s3, p3, _ = snmp.port_stats({**w2, "in": {"1": str(1000 + 115_000_000 * 900)}, "ein": {"1": "155"}, "poe_budget": {}}, cur, s2, 2800, {"Gi1/0/2": "NAS"})
        self.assertEqual([k for k, _, _ in p3], ["port:down:Gi1/0/2"])
        cur[1]["up"] = True
        self.assertEqual(snmp.port_stats({"admin": {}}, cur, s3, 3700, {"Gi1/0/2": "NAS"})[2], [])

    def test_counter_reset_and_thresholds_off(self):
        s1 = {"ts": 1000, "ports": {"1": {"in": 5000, "out": 5000, "err": 900, "up": True}}}
        i, _, p, _ = snmp.port_stats({"in": {"1": "10"}, "out": {"1": "6000"}, "ein": {"1": "3"}}, ifaces()[:1], s1, 1900)
        self.assertEqual(("in_bps" in i[0], i[0]["out_bps"], "err" in i[0], p), (False, 9, False, []))   # Zähler nach Neustart kleiner: überspringen
        s2 = {"ts": 1000, "ports": {"1": {"in": 0, "out": 0, "err": 0, "up": True}}}
        _, _, p, _ = snmp.port_stats({"in": {"1": "0"}, "out": {"1": "0"}, "ein": {"1": "500"}}, ifaces()[:1], s2, 1900, th={"port_err": 0})
        self.assertEqual(p, [])
        self.assertTrue(hasattr(connectors, "port_stats"))


class WifiPortTests(unittest.TestCase):
    """WLAN-Schnittstellen (UniFi: wifi1ap4) zählen im Normalbetrieb Sendefehler. Bewertet wird die Quote, nicht die Zahl."""

    def wifi(self):
        return snmp.build_ifaces({"name": {"1": "eth0", "2": "wifi1ap4", "3": "ath0", "4": "wlan0"}, "type": {"1": "6", "2": "6", "3": "6", "4": "6"}, "alias": {"3": "Gast 2.4"},
                                  "oper": {"1": "1", "2": "1", "3": "1", "4": "1"}})

    def test_wireless_is_recognised_by_name(self):
        self.assertEqual([(i["name"], bool(i.get("wifi"))) for i in self.wifi()], [("eth0", False), ("wifi1ap4", True), ("ath0", True), ("wlan0", True)])

    def test_rate_instead_of_count(self):
        s1 = {"ts": 1000, "ports": {str(n): {"in": 0, "out": 0, "err": 0, "ein": 0, "eout": 0, "pin": 0, "pout": 0, "up": True} for n in (1, 2, 3, 4)}}
        # wifi1ap4: 297 Sendefehler auf 60.000 Pakete (0,5 %) → kein Problem. ath0: 400 auf 10.000 (3,8 %) → Problem.
        # wlan0: 300 Fehler, aber nur 200 Pakete → zu wenig Verkehr für eine Aussage. eth0: Kabel, 150 Fehler → Problem wie bisher.
        w = {"ein": {"1": "150"}, "eout": {"2": "297", "3": "400", "4": "300"},
             "pin": {"2": "90000", "3": "50000", "4": "100"}, "pout": {"2": "60000", "3": "10000", "4": "200"}}
        i, s2, p, _ = snmp.port_stats(w, self.wifi(), s1, 1900)
        self.assertEqual([k for k, _, _ in p], ["port:err:eth0", "port:err:ath0"])
        self.assertEqual((i[1]["err"], i[1]["err_pct"], i[2]["err_pct"], "err_pct" in i[3], "err_pct" in i[0]), (297, 0.5, 3.8, False, False))
        self.assertIn("Port ath0 (Gast 2.4): 3,8 % Übertragungsfehler seit dem letzten Abgleich (400 von 10.400 gesendeten Paketen)", p[1][2])
        self.assertEqual((s2["ports"]["2"]["eout"], s2["ports"]["2"]["pout"]), (297, 60000))

    def test_threshold_off_no_counters_and_old_state(self):
        s1 = {"ts": 1000, "ports": {"2": {"in": 0, "out": 0, "err": 0, "ein": 0, "eout": 0, "pin": 0, "pout": 0, "up": True}}}
        w = {"eout": {"2": "5000"}, "pout": {"2": "10000"}}
        one = lambda: [x for x in self.wifi() if x["name"] == "wifi1ap4"]                               # noqa: E731
        self.assertEqual(len(snmp.port_stats(w, one(), s1, 1900)[2]), 1)
        self.assertEqual(snmp.port_stats(w, one(), s1, 1900, th={"port_err_wifi": 0})[2], [])            # Prüfung abgeschaltet
        self.assertEqual(snmp.port_stats({"eout": {"2": "5000"}}, one(), s1, 1900)[2], [])               # Gerät liefert keine Paketzähler
        old = {"ts": 1000, "ports": {"2": {"in": 0, "out": 0, "err": 0, "up": True}}}                    # Zählerstand von vor dem Update
        self.assertEqual(snmp.port_stats(w, one(), old, 1900)[2], [])
        self.assertEqual(snmp.port_stats({"ein": {"2": "9000"}, "pin": {"2": "1000"}}, one(), s1, 1900)[2][0][2],
                         "Port wifi1ap4: 90,0 % Übertragungsfehler seit dem letzten Abgleich (9.000 von 10.000 empfangenen Paketen)")


class SnmpSyncTests(unittest.TestCase):
    def test_full_sync_twice_writes_rates_history_and_alert(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from app import db, monitor
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for key, value in (("DATA", Path(tmp.name)), ("DB", Path(tmp.name) / "test.db")):
            p = patch.object(db, key, value)
            p.start()
            self.addCleanup(p.stop)
        db.init()
        monitor.init()
        sw = db.insert("devices", {"name": "Switch", "ip": "192.168.1.2", "type": "switch"})
        nas = db.insert("devices", {"name": "NAS", "ip": "192.168.1.30", "type": "nas"})
        db.insert("links", {"a_id": sw, "b_id": nas, "a_port": "Gi1", "kind": "cable"})
        integ = db.one("SELECT * FROM integrations WHERE id=?", (db.insert("integrations", {"kind": "snmp", "name": "sw", "device_id": sw,
                       "config": {"host": "192.168.1.2", "community": "public"}, "enabled": 1}),))
        state = {"in": 0, "oper": "1", "t": 1_800_000_000}
        sent = []

        def walk(host, com, oid):
            return {"1.3.6.1.2.1.1": {"5.0": "sw1", "1.0": "Testswitch"}, "1.3.6.1.2.1.31.1.1.1.1": {"1": "Gi1"}, "1.3.6.1.2.1.2.2.1.3": {"1": "6"},
                    "1.3.6.1.2.1.2.2.1.8": {"1": state["oper"]}, "1.3.6.1.2.1.31.1.1.1.15": {"1": "1000"},
                    "1.3.6.1.2.1.31.1.1.1.6": {"1": str(state["in"])}, "1.3.6.1.2.1.31.1.1.1.10": {"1": "0"}}.get(oid, {})
        with patch.object(snmp, "_walk", walk), patch.object(snmp.shutil, "which", lambda n: "/usr/bin/snmpwalk"), \
                patch.object(db, "now", lambda: state["t"]), patch.object(monitor, "queue", lambda text, area="other", event="down": sent.append(text)):
            snmp.sync_snmp(integ)
            state.update(t=state["t"] + 900, **{"in": 12_500_000 * 900})        # 100 Mbit/s
            status = snmp.sync_snmp(integ)
            meta = db.one("SELECT meta FROM devices WHERE id=?", (sw,))["meta"]
            self.assertEqual((meta["ifaces"][0]["in_bps"], meta["ifaces"][0]["util"], meta["port_problems"]), (100_000_000, 10.0, []))
            self.assertEqual({r["key"]: r["v"] for r in db.q("SELECT key, v FROM metrics WHERE device_id=?", (sw,))}, {"port:Gi1:in": 100.0, "port:Gi1:out": 0.0})
            self.assertNotIn("auffällig", status)
            state.update(t=state["t"] + 900, oper="2")                          # Link zum NAS fällt weg
            status = snmp.sync_snmp(integ)
            self.assertIn("1 auffällig", status)
            self.assertEqual(len(sent), 1)
            self.assertIn("Port Gi1 zu NAS hat keinen Link mehr", sent[0])
            snmp.sync_snmp(integ)
            self.assertEqual(len(sent), 1)                                      # bleibt ein Problem, wird aber nicht erneut gemeldet
            from app import reports, tasks
            row = [r for r in reports.patchstate()["rows"] if r["id"] == sw][0]
            self.assertEqual((row["level"], row["problems"][0]["key"]), ("bad", "port:down:Gi1"))
            self.assertTrue([t for t in tasks.derived() if t["key"].startswith(f"port:{sw}:")])


class WifiSyncTests(unittest.TestCase):
    def test_packet_counters_only_for_wireless_with_32bit_fallback(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from app import db, monitor
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for key, value in (("DATA", Path(tmp.name)), ("DB", Path(tmp.name) / "test.db")):
            p = patch.object(db, key, value)
            p.start()
            self.addCleanup(p.stop)
        db.init()
        monitor.init()
        state = {"t": 1_800_000_000, "names": {"1": "eth0"}, "eout": 0, "pout": 0}
        asked, sent = [], []

        def walk(host, com, oid):
            asked.append(oid)
            return {"1.3.6.1.2.1.1": {"5.0": "AP-Keller", "1.0": "UAP"}, "1.3.6.1.2.1.31.1.1.1.1": state["names"],
                    "1.3.6.1.2.1.2.2.1.3": {k: "6" for k in state["names"]}, "1.3.6.1.2.1.2.2.1.8": {k: "1" for k in state["names"]},
                    "1.3.6.1.2.1.2.2.1.20": {"2": str(state["eout"])}, "1.3.6.1.2.1.2.2.1.17": {"2": str(state["pout"])}}.get(oid, {})

        def run(dev_ip):
            integ = db.one("SELECT * FROM integrations WHERE id=?", (db.insert("integrations", {"kind": "snmp", "name": dev_ip,
                           "config": {"host": dev_ip, "community": "public"}, "enabled": 1}),))
            return integ
        with patch.object(snmp, "_walk", walk), patch.object(snmp.shutil, "which", lambda n: "/usr/bin/snmpwalk"), \
                patch.object(db, "now", lambda: state["t"]), patch.object(monitor, "queue", lambda text, area="other", event="down": sent.append(text)):
            snmp.sync_snmp(run("192.168.1.2"))                                   # Switch ohne WLAN: keine Paketzähler abfragen
            self.assertFalse([o for o in asked if o in sum(snmp.PKT_OIDS.values(), ())])
            state["names"] = {"1": "eth0", "2": "wifi1ap4"}
            ap = run("192.168.1.3")
            snmp.sync_snmp(ap)
            self.assertIn("1.3.6.1.2.1.31.1.1.1.11", asked)                      # erst 64 Bit ...
            self.assertIn("1.3.6.1.2.1.2.2.1.17", asked)                         # ... dann 32 Bit, weil die 64-Bit-Tabelle leer war
            state.update(t=state["t"] + 900, eout=297, pout=60_000)              # 0,5 %: Normalbetrieb
            self.assertNotIn("auffällig", snmp.sync_snmp(ap))
            state.update(t=state["t"] + 900, eout=297 + 900, pout=60_000 + 9_100)   # 9 %: Funkproblem
            self.assertIn("1 auffällig", snmp.sync_snmp(ap))
            self.assertEqual(len(sent), 1)
            self.assertIn("Port wifi1ap4: 9,0 % Übertragungsfehler seit dem letzten Abgleich (900 von 10.000 gesendeten Paketen)", sent[0])
