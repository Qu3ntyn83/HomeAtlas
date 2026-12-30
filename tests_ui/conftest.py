"""Tests der Oberfläche im echten Browser (Playwright).

Jeder Testlauf startet HomeAtlas mit leerem Datenverzeichnis auf einem freien Port und meldet sich als Admin an.
Aufruf:  pytest tests_ui            (braucht: pip install playwright && playwright install chromium)
Ein vorhandenes Chrome lässt sich mit HOMEATLAS_CHROME=/pfad/zu/chrome nutzen.
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
ADMIN = {"username": "admin", "password": "admin-passwort"}
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class App:
    """Ein laufendes HomeAtlas mit eigenem Datenverzeichnis."""

    def __init__(self):
        self.dir = tempfile.TemporaryDirectory()
        self.port = _free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        env = {**os.environ, "HOMEATLAS_DATA": self.dir.name, "HOMEATLAS_NO_SCHEDULER": "1", "HOMEATLAS_PASSWORD": ADMIN["password"],
               "HOMEATLAS_USER": ADMIN["username"], "HOMEATLAS_SECRET_KEY": "", "NO_PROXY": "127.0.0.1,localhost"}
        self.proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(self.port), "--log-level", "warning"],
                                     cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for _ in range(100):
            try:
                NO_PROXY.open(self.url + "/healthz", timeout=1)
                break
            except OSError:
                if self.proc.poll() is not None:
                    raise RuntimeError("HomeAtlas startet nicht: " + self.proc.stderr.read().decode()[-800:]) from None
                time.sleep(0.1)
        else:
            raise RuntimeError("HomeAtlas antwortet nicht")
        self.api = httpx.Client(base_url=self.url, timeout=30, trust_env=False)
        assert self.api.post("/api/auth/login", json=ADMIN).status_code == 200

    def device(self, **kw):
        r = self.api.post("/api/devices", json=kw)
        assert r.status_code < 300, r.text
        return r.json()["id"]

    def link(self, a, b, kind="cable", **kw):
        r = self.api.post("/api/links", json={"a_id": a, "b_id": b, "kind": kind, **kw})
        assert r.status_code < 300, r.text
        return r.json()["id"]

    def close(self):
        self.api.close()
        self.proc.terminate()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.dir.cleanup()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        chrome = os.environ.get("HOMEATLAS_CHROME")
        b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
        yield b
        b.close()


@pytest.fixture(scope="module")
def app():
    a = App()
    yield a
    a.close()


def seed(a):
    """Kleines Homelab: Internet – Firewall – zwei Switches – Host mit VM, NAS, PC, ein Bereich mit sechs WLAN-Geräten."""
    ids = {}
    for name, typ, parent, ip, status in (("Internet", "internet", None, None, "online"), ("Firewall", "firewall", None, "192.168.1.1", "online"),
                                          ("Switch A", "switch", None, None, "online"), ("Switch B", "switch", None, None, "online"),
                                          ("Host", "server", None, "192.168.1.20", "online"), ("VM Docker", "vm", "Host", "192.168.1.40", "online"),
                                          ("NAS", "nas", None, "192.168.1.30", "offline"), ("PC", "client", None, "192.168.1.60", "online"),
                                          ("AP", "ap", None, "192.168.1.5", "online"), ("Smarthome", "group", None, None, "online")):
        ids[name] = a.device(name=name, type=typ, parent_id=ids.get(parent), ip=ip, status=status)
    for x, y, k in (("Internet", "Firewall", "wan"), ("Firewall", "Switch A", "cable"), ("Switch A", "Switch B", "cable"), ("Switch A", "Host", "cable"),
                    ("Switch B", "NAS", "cable"), ("Switch B", "PC", "cable"), ("Switch A", "PC", "wlan"), ("Switch A", "AP", "cable")):
        a.link(ids[x], ids[y], k)
    for n in range(6):
        ids[f"Lampe {n}"] = a.device(name=f"Lampe {n}", type="iot", parent_id=ids["Smarthome"], status="online")
        a.link(ids[f"Lampe {n}"], ids["AP"], "wlan")
    return ids


@pytest.fixture(scope="module")
def lab(app):
    return seed(app)


class Ui:
    """Eine angemeldete Seite, die Skriptfehler sammelt."""

    def __init__(self, browser, app, width=1400, height=900, user=None):
        self.app, self.errors = app, []
        self.ctx = browser.new_context(viewport={"width": width, "height": height})
        self.page = self.ctx.new_page()
        self.page.on("pageerror", lambda e: self.errors.append(f"Skriptfehler: {e}"))
        self.page.on("console", lambda m: self.errors.append(f"Konsole: {m.text}") if m.type == "error" and "favicon" not in m.text else None)
        self.page.on("dialog", lambda d: d.accept())
        self.page.goto(app.url + "/")
        self.page.wait_for_selector("input[type=password]")
        u = user or ADMIN
        self.page.fill("input[name=username], #user, input[type=text]", u["username"])
        self.page.fill("input[type=password]", u["password"])
        self.page.keyboard.press("Enter")
        self.page.wait_for_selector("#side button[data-view]")
        self.page.wait_for_function("typeof HA !== 'undefined' && !!HA.S && Array.isArray(HA.S.devices)")

    def go(self, view):
        if self.page.evaluate("document.querySelector('#side').getBoundingClientRect().right <= 1"):
            self.page.click("#burger")                         # schmale Fenster: Menü erst öffnen
            self.page.wait_for_function("document.querySelector('#side').getBoundingClientRect().left >= 0")
        lead = {"tasks": "insights", "finds": "devices", "backups": "patch", "ipam": "nets", "integ": "system", "flows": "monitor"}.get(view)
        self.page.click(f'#side button[data-view="{lead or view}"]')
        if lead:                                              # Unterseite: ihr Reiter steht über der Seite, nicht im Menü
            self.page.click(f'#subtabs button[data-subview="{view}"]')
        self.page.wait_for_function("v => HA.st.view === v", arg=view)
        self.page.wait_for_timeout(350)
        return self.page

    def reload_state(self):
        self.page.evaluate("HA.load(true)")
        self.page.wait_for_timeout(250)

    def overflow(self):
        return self.page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")

    def close(self):
        self.ctx.close()


@pytest.fixture
def ui(browser, app):
    u = Ui(browser, app)
    yield u
    u.close()
    assert not u.errors, u.errors


@pytest.fixture
def phone(browser, app):
    u = Ui(browser, app, 390, 844)
    yield u
    u.close()
    assert not u.errors, u.errors
