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
