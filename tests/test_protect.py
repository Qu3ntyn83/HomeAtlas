import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import db, monitor, protect, tasks

H = 3600


class ProtectTests(unittest.TestCase):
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
        self.pve = db.insert("devices", {"name": "pve", "type": "server", "hostname": "pve.home.lan"})
        self.vm = db.insert("devices", {"name": "D-Dock-00", "type": "vm", "parent_id": self.pve, "ext_id": "guest/101"})
        self.ct = db.insert("devices", {"name": "pihole", "type": "lxc", "parent_id": self.pve, "ext_id": "guest/102"})
        self.nas = db.insert("devices", {"name": "QNAP", "type": "nas"})
        self.integ = db.one("SELECT * FROM integrations WHERE id=?", (db.insert("integrations", {"kind": "pbs", "enabled": 1, "config": {"host": "pbs", "token_id": "a@pbs!t", "token_secret": "s"}}),))
        self.now = db.now()

    def pbs(self, vm_age=2 * H, usage=50):
        data = {"/admin/datastore": [{"store": "tank"}],
                "/admin/datastore/tank/groups": [{"backup-type": "vm", "backup-id": "101", "last-backup": self.now - vm_age, "backup-count": 14},
                                                 {"backup-type": "ct", "backup-id": "102", "last-backup": self.now - 3 * H, "backup-count": 7},
                                                 {"backup-type": "host", "backup-id": "pve", "last-backup": self.now - 5 * H, "backup-count": 3, "comment": "etc"},
                                                 {"backup-type": "vm", "backup-id": "999", "last-backup": self.now - 4 * H, "backup-count": 1}],
                "/status/datastore-usage": [{"store": "tank", "total": 1000, "used": usage * 10}]}
        return protect.sync_pbs(self.integ, get=lambda p: data[p])

    def test_pbs_mapping_and_coverage(self):
        self.assertEqual(self.pbs(), "1 Datastore(s), 4 gesicherte Systeme")
        o = protect.overview()
        by = {r["key"]: r for r in o["rows"]}
        self.assertEqual((by["tank/vm/101"]["device"], by["tank/ct/102"]["device"], by["tank/host/pve"]["device"], by["tank/vm/999"]["device"]),
                         ("D-Dock-00", "pihole", "pve", None))
        self.assertEqual(o["counts"], {"bad": 0, "warn": 0, "ok": 5})
        self.assertEqual([m["name"] for m in o["missing"]], ["QNAP"])                       # wird nirgends gesichert

    def test_stale_store_full_and_notify_once(self):
        self.pbs(vm_age=80 * H, usage=95)
        o = protect.overview()
        bad = {r["key"]: r["problem"] for r in o["rows"] if r["level"] == "bad"}
        self.assertEqual(bad, {"store:tank": "Datastore tank zu 95 % voll", "tank/vm/101": "letzte Sicherung vor 3 Tagen"})
        protect.tick()
        protect.tick()
        self.assertEqual(sorted(self.sent), ["💾 D-Dock-00: letzte Sicherung vor 3 Tagen", "💾 Datastore tank: Datastore tank zu 95 % voll"])
        self.assertIn("Sicherung prüfen: D-Dock-00", [t["title"] for t in tasks.derived()])
        self.pbs(vm_age=100 * H, usage=95)                                                  # einen Tag später: keine neue Meldung
        protect.tick()
        self.assertEqual(len(self.sent), 2)
        self.pbs()                                                                          # wieder gut, dann wieder schlecht: neue Meldung
        protect.tick()
        self.pbs(vm_age=80 * H)
        protect.tick()
        self.assertEqual(len(self.sent), 3)

    def test_manual_assignment_survives_sync(self):
        self.pbs()
        jid = next(r["id"] for r in protect.overview()["rows"] if r["key"] == "tank/vm/999")
        protect.assign(jid, {"device_id": self.nas})
        self.pbs()
        r = next(r for r in protect.overview()["rows"] if r["key"] == "tank/vm/999")
        self.assertEqual((r["device"], r["manual"]), ("QNAP", 1))
        self.assertEqual(protect.overview()["missing"], [])
        db.delete_device(self.nas)
        self.assertIsNone(next(r for r in protect.overview()["rows"] if r["key"] == "tank/vm/999")["device_id"])

    def test_backrest(self):
        ms = lambda t: str(int(t * 1000))                                                   # noqa: E731
        ops = [{"planId": "pve", "repoId": "b2", "status": "STATUS_SUCCESS", "unixTimeStartMs": ms(self.now - 30 * H), "unixTimeEndMs": ms(self.now - 29 * H), "operationBackup": {}},
               {"planId": "pve", "repoId": "b2", "status": "STATUS_ERROR", "displayMessage": "repo locked", "unixTimeEndMs": ms(self.now - 5 * H), "operationBackup": {}},
               {"planId": "pve", "status": "STATUS_SUCCESS", "unixTimeEndMs": ms(self.now - 1 * H), "operationForget": {}},
               {"planId": "docs", "repoId": "b2", "status": "STATUS_WARNING", "unixTimeEndMs": ms(self.now - 2 * H), "operationBackup": {}},
               {"planId": "docs", "status": "STATUS_INPROGRESS", "unixTimeStartMs": ms(self.now), "operationBackup": {}}]
        i = db.one("SELECT * FROM integrations WHERE id=?", (db.insert("integrations", {"kind": "backrest", "enabled": 1, "config": {"host": "x"}}),))
        self.assertEqual(protect.sync_backrest(i, post=lambda path, body: {"operations": ops}), "2 Pläne")
        by = {r["key"]: r for r in protect.overview()["rows"]}
        self.assertEqual((by["pve"]["device"], by["pve"]["level"], by["pve"]["problem"]), ("pve", "bad", "letzte Sicherung fehlgeschlagen (repo locked)"))
        self.assertEqual((by["docs"]["level"], by["docs"]["device"]), ("ok", None))
        self.assertEqual(protect.backrest_parse(None), [])

    def test_backrest_sends_selector(self):
        # Backrest ab 1.x lehnt GetOperations mit leerem Body ab ("empty selector", HTTP 500); {"selector": {}} liefert alle Operationen
        seen = []
        i = db.one("SELECT * FROM integrations WHERE id=?", (db.insert("integrations", {"kind": "backrest", "enabled": 1, "config": {"host": "x"}}),))
        protect.sync_backrest(i, post=lambda path, body: seen.append((path, body)) or {"operations": []})
        self.assertEqual(seen, [("/v1.Backrest/GetOperations", {"selector": {}})])


if __name__ == "__main__":
    unittest.main()
