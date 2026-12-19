import unittest

from app.connectors import endpoint
from app.fingerprints import identify


def host(ports, titles=None):
    http = {str(p): {"title": t, "server": "", "scheme": "https" if p == 443 else "http"} for p, t in (titles or {}).items()}
    return identify({"ip": "192.0.2.10", "mac": None, "vendor": "", "hostname": "", "ports": ports, "http": http, "snmp": {}})


def ha(result):
    return next((s for s in result["suggestions"] if s["connector"] == "homeassistant"), None)


class HomeAssistantTests(unittest.TestCase):
    def test_classic_port(self):
        r = host([8123], {8123: "Home Assistant"})
        self.assertEqual(r["os"], "Home Assistant")
        self.assertEqual(r["url"], "http://192.0.2.10:8123")
        self.assertEqual(ha(r)["config"]["host"], "http://192.0.2.10:8123")

    def test_classic_port_without_title(self):
        self.assertIsNotNone(ha(host([8123])))

    def test_new_haos_on_port_80(self):
        # Home Assistant OS ab 2026.8 lauscht nach einer Neuinstallation auf Port 80
        r = host([22, 80], {80: "Home Assistant"})
        self.assertEqual((r["type"], r["icon"], r["os"]), ("server", "home-assistant", "Home Assistant"))
        self.assertEqual(r["url"], "http://192.0.2.10")
        self.assertIn("Port 80", ha(r)["reason"])
        self.assertEqual(endpoint(ha(r)["config"], 8123, "http"), ("http", "192.0.2.10", 80))

    def test_https_port(self):
        r = host([443], {443: "Home Assistant"})
        self.assertEqual(endpoint(ha(r)["config"], 8123, "http"), ("https", "192.0.2.10", 443))

    def test_classic_port_wins(self):
        r = host([80, 8123], {80: "Home Assistant", 8123: "Home Assistant"})
        self.assertEqual(r["url"], "http://192.0.2.10:8123")

    def test_other_pages_on_port_80(self):
        # Seiten, die Home Assistant nur erwähnen, sind kein Home Assistant
        self.assertIsNone(ha(host([80], {80: "Home Assistant Dashboards – Wiki"})))
        self.assertIsNone(ha(host([80], {80: "Welcome to nginx!"})))


if __name__ == "__main__":
    unittest.main()
