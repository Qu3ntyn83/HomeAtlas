import time

import pytest

from tests_ui.conftest import Ui

VIEWS = ["insights", "devices", "topo", "monitor", "services", "patch", "backups", "tasks", "racks", "nets", "ipam", "finds", "integ", "system"]


@pytest.mark.parametrize("view", VIEWS)
def test_ansicht_oeffnet_ohne_fehler(ui, lab, view):
    page = ui.go(view)
    assert len(page.inner_text("#main").strip()) > 15 or view == "topo"
    assert ui.overflow() <= 0


@pytest.mark.parametrize("view", VIEWS)
def test_handy_kein_seitliches_scrollen(phone, lab, view):
    phone.go(view)
    assert phone.overflow() <= 0, f"{view} ist auf 390 px breiter als der Bildschirm"


def test_topologie_buendelt_und_merkt_den_schalter(ui, lab):
    page = ui.go("topo")
    count = lambda sel: page.locator(sel).count()                                   # noqa: E731
    assert count("#links .bundle") == 1
    assert "6× WLAN" in page.locator("#links .bundle text").first.text_content()
    bundled = count("#links .link")
    page.click('[data-act="bundle"]')
    page.wait_for_timeout(200)
    assert count("#links .bundle") == 0 and count("#links .link") == bundled + 5
    page.reload()
    page.wait_for_function("typeof HA !== 'undefined' && !!HA.S && Array.isArray(HA.S.devices)")
    assert page.evaluate("HA.st.bundleOn") is False                                        # gilt je Browser weiter
    page = ui.go("topo")                                                                   # nach dem Laden öffnet sich die Übersicht
    page.click('[data-act="bundle"]')
    page.wait_for_timeout(200)
    assert count("#links .bundle") == 1


def test_buendel_listet_einzelverbindungen_und_gewaehltes_geraet_bekommt_eigene_linie(ui, lab):
    page = ui.go("topo")
    x, y = page.evaluate("(()=>{const h=document.querySelector('#links .bundle .hit');const q=h.getPointAtLength(h.getTotalLength()/2);const m=h.getScreenCTM();return [q.x*m.a+m.e,q.y*m.d+m.f]})()")
    page.mouse.click(x, y)
    page.wait_for_selector("#panel h2")
    assert "6 Verbindungen" in page.inner_text("#panel h2")
    page.evaluate("HA.hook.closePanel()")
    page.evaluate(f"HA.ACT.show({{id: {lab['Lampe 3']}}})")
    page.wait_for_timeout(250)
    assert page.locator("#links .link.own").count() == 1
    assert "5× WLAN" in page.locator("#links .bundle text").first.text_content()
    page.evaluate("HA.hook.closePanel()")
    page.wait_for_timeout(200)
    assert page.locator("#links .link.own").count() == 0


def test_geraet_anlegen_bearbeiten_loeschen(ui, lab):
    page = ui.go("topo")
    page.evaluate("HA.ACT.show({id: %d})" % lab["PC"])
    page.wait_for_selector("#panel")
    page.click('#panel button:has-text("Bearbeiten")')
    page.fill("#panel [name=note]", "steht im Büro")
    page.click("#panel button[type=submit]")
    page.wait_for_function("id => (HA.S.devices.find(d => d.id === id) || {}).note === 'steht im Büro'", arg=lab["PC"])
    new = ui.app.device(name="Wegwerfgerät", type="client")
    ui.reload_state()
    assert page.evaluate("id => !!HA.S.devices.find(d => d.id === id)", new)
    ui.app.api.delete(f"/api/devices/{new}")
    ui.reload_state()
    assert not page.evaluate("id => !!HA.S.devices.find(d => d.id === id)", new)


def test_dashboard_saetze_und_ausfallpruefung(ui, lab):
    ui.app.api.put(f"/api/devices/{lab['PC']}", json={"name": "Büro-PC"})
    ui.reload_state()
    page = ui.go("insights")
    page.wait_for_selector("#ins-hist .ins-event")
    text = page.inner_text("#ins-hist")
    assert "heißt jetzt „Büro-PC“" in text and "{" not in text                       # Sätze, kein JSON
    page.click(".ins-pick .cbin")
    page.keyboard.type("Switch B")
    page.keyboard.press("Enter")
    page.wait_for_selector(".ins-sum")
    out = page.inner_text("#ins-impact")
    assert "Vom Internetzugang abgeschnitten" in out and "NAS" in out
    assert "Büro-PC" in out.split("nicht betroffen")[1]                              # hat WLAN als zweiten Weg
    ui.app.api.put(f"/api/devices/{lab['PC']}", json={"name": "PC"})


def test_aufgaben_anlegen_und_erledigen(ui, lab):
    page = ui.go("tasks")
    page.click('[data-act="taskNew"]')
    page.fill("#panel [name=title]", "Filter reinigen")
    page.fill("#panel [name=due]", "2020-01-01")
    page.click("#panel button[type=submit]")
    page.wait_for_selector(".task.overdue")
    assert "Filter reinigen" in page.inner_text(".task.overdue")
    assert "NAS" in page.inner_text(".lage")                                         # das NAS ist offline, also steht es in der Lage
    page.click(".task.overdue .tick")
    page.wait_for_selector(".task.overdue", state="detached")


def test_patchstand_zeigt_meldung_mit_meldeschluessel(ui, lab):
    key = ui.app.api.post("/api/auth/keys", json={"name": "Melder", "role": "report"}).json()["token"]
    import httpx
    with httpx.Client(base_url=ui.app.url, trust_env=False, headers={"Authorization": "Bearer " + key}) as k:
        r = k.post("/api/report", json={"host": "host", "ips": ["192.168.1.20"], "os": "Debian 12", "now": time.time(),
                                        "updates": {"total": 7, "security": 2, "reboot": True}, "disks": [{"mount": "/", "used_pct": 95, "size_gb": 50}]})
        assert r.json()["matched"] is True
        assert k.get("/api/state").status_code == 403                                # der Schlüssel darf sonst nichts
    page = ui.go("patch")
    page.wait_for_selector(".svct")
    row = page.inner_text(".svct tbody tr >> nth=0")
    assert "Host" in row and "davon 2 Sicherheit" in row and "steht aus" in row and "95 %" in row


def test_anbindungen_fehler_oben_gruppen_und_suche(ui, lab):
    a = ui.app.api
    for n in range(8):
        a.post("/api/integrations", json={"kind": "snmp", "name": f"Switch-{n}", "enabled": 0, "config": {"host": f"192.0.2.{n + 1}", "community": "public"}})
    bad = a.post("/api/integrations", json={"kind": "qnap", "name": "Kaputt", "enabled": 0, "config": {"host": "127.0.0.1", "port": "9", "user": "a", "password": "b"}}).json()["id"]
    assert a.post(f"/api/integrations/{bad}/sync").json()["status"].startswith("Fehler")
    ui.reload_state()
    page = ui.go("integ")
    assert "Kaputt" in page.inner_text(".igerr")
    assert page.evaluate("document.querySelector('.igg[data-kind=snmp]').open") is False   # große Gruppe ohne Fehler: zu
    assert page.evaluate("document.querySelector('.igg[data-kind=qnap]').open") is True
    assert "SuperGeheim" not in page.content()
    page.fill("#integq", "switch-3")
    page.wait_for_timeout(200)
    assert page.locator(".igg[data-kind] .igr").count() == 1
    assert page.evaluate("document.activeElement.id") == "integq"
    page.fill("#integq", "")
    page.click('[data-act="integPick"]')
    assert page.locator(".igpick").count() >= 14


def test_nur_lesen_sieht_keine_schreibknoepfe(browser, app, lab):
    r = app.api.post("/api/auth/users", json={"username": "gast", "password": "gast-passwort-1", "role": "read"})
    assert r.status_code < 300, r.text
    ui = Ui(browser, app, user={"username": "gast", "password": "gast-passwort-1"})
    try:
        for view, forbidden in (("tasks", '[data-act="taskNew"]'), ("services", '[data-act="svcPublish"]'), ("integ", '[data-act="integPick"]')):
            page = ui.go(view)
            visible = page.locator(forbidden).count() and page.locator(forbidden).first.is_visible()
            if visible:                                                              # sichtbar ist erlaubt, wirken darf es nicht
                page.locator(forbidden).first.click()
                page.wait_for_timeout(200)
                assert not page.locator("#panel form").count() or not page.locator("#panel").is_visible(), f"{forbidden} öffnet ein Formular für ein Lesekonto"
        assert app.api.get("/api/state").status_code == 200
        import httpx
        with httpx.Client(base_url=app.url, trust_env=False) as g:
            g.post("/api/auth/login", json={"username": "gast", "password": "gast-passwort-1"})
            assert g.post("/api/devices", json={"name": "x", "type": "client"}).status_code == 403
            assert g.get("/api/auth/keys").status_code == 403
    finally:
        ui.close()
    assert not ui.errors, ui.errors


GEFAEHRLICH = ("del", "sync", "run", "ctl", "done", "drop", "skip", "cleanup", "scan", "export", "restore", "logout", "undo", "approve", "reject",
               "ignore", "backup", "clear", "bulk", "merge", "import", "preset", "test", "push", "remove", "reset", "upload", "relayout")


@pytest.mark.parametrize("view", VIEWS)
def test_alle_ungefaehrlichen_knoepfe_ohne_skriptfehler(ui, lab, view):
    """Klickt in jeder Ansicht jeden Knopf, der nichts löscht oder auslöst, und schließt das Panel wieder.
    Findet Tippfehler und vergessene Importe in Code, den sonst kein Test erreicht."""
    page = ui.go(view)
    acts = page.evaluate("[...new Set([...document.querySelectorAll('#main [data-act], #vbar [data-act], #tools [data-act]')]"
                         ".filter(b => b.offsetParent !== null).map(b => b.dataset.act))]")
    acts = [a for a in acts if not any(g in a.lower() for g in GEFAEHRLICH)]
    for act in acts:
        b = page.locator(f'#main [data-act="{act}"], #vbar [data-act="{act}"], #tools [data-act="{act}"]').first
        if not b.count() or not b.is_visible():
            continue
        b.click(timeout=3000, no_wait_after=True)
        page.wait_for_timeout(120)
        assert not ui.errors, f"{view}: Klick auf {act}: {ui.errors}"
        page.evaluate("HA.hook.closePanel()")
        if page.evaluate("HA.st.view") != view:
            ui.go(view)
    # dazu: jedes Gerät einmal öffnen und das Bearbeiten-Formular aufmachen
    if view == "topo":
        for name in ("Firewall", "Host", "VM Docker", "NAS", "Smarthome", "Lampe 1"):
            page.evaluate("id => HA.ACT.show({id})", lab[name])
            page.wait_for_timeout(100)
            edit = page.locator('#panel button:has-text("Bearbeiten")')
            if edit.count():
                edit.first.click()
                page.wait_for_timeout(100)
            page.evaluate("HA.hook.closePanel()")
        assert not ui.errors, ui.errors


def test_dienst_direkt_aus_dem_geraet_anlegen(ui, lab):
    page = ui.go("topo")
    page.evaluate("HA.ACT.show({id: %d})" % lab["VM Docker"])
    page.click('#panel button:has-text("Als Dienst anlegen")')
    page.wait_for_selector("#panel form [name=url]")
    assert page.input_value("#panel [name=name]") == "VM Docker"                 # aus dem Gerät vorbelegt
    assert page.input_value("#panel [name=device_id]") == str(lab["VM Docker"])
    page.fill("#panel [name=url]", "http://192.168.1.40:9000")
    page.click("#panel button[type=submit]")
    page.wait_for_function("id => HA.S.services.some(s => s.device_id === id && s.url === 'http://192.168.1.40:9000')", arg=lab["VM Docker"])
    page.wait_for_selector('#panel a[href="http://192.168.1.40:9000"]')          # zurück im Gerät, der Dienst steht dort
    assert page.evaluate("HA.st.view") == "topo"


def test_dienste_schlagen_docker_container_vor(ui, lab):
    cid = ui.app.device(name="n8n", type="container", parent_id=lab["VM Docker"], ports=[15678], status="online",
                        meta={"image": "docker.n8n.io/n8nio/n8n:latest", "portmap": {"5678": 15678}})
    page = ui.go("services")
    box = page.locator(".svccand")
    assert "n8n" in box.text_content() and "192.168.1.40:15678" in box.text_content()
    box.locator('button[data-act="svcCand"][data-id="%d"]' % cid).click()
    page.wait_for_function("id => HA.S.services.some(s => s.device_id === id && s.url === 'http://192.168.1.40:15678' && s.icon === 'n8n')", arg=cid)
    page.wait_for_function("id => !document.querySelector('.svccand button[data-id=\"' + id + '\"]')", arg=cid)


def test_geraet_zeigt_hardware_zustand_und_inventar(ui, lab):
    r = ui.app.api.post("/api/report", json={"host": "host", "device_id": lab["Host"], "interval_min": 5, "updates": {"total": 0},
                                              "health": {"smart": [{"dev": "sda", "model": "WD Red", "ok": False, "temp": 41}],
                                                         "pools": [{"name": "tank", "kind": "zfs", "state": "DEGRADED"}], "temp": 61},
                                              "hw": {"vendor": "Supermicro", "model": "X11", "cpu": "Xeon E-2236", "cores": 12, "ram_mb": 65536,
                                                     "disks": [{"name": "sda", "size_gb": 4000, "rota": True, "model": "WD Red", "serial": "W1"}]}})
    assert r.status_code == 200 and r.json()["matched"], r.text
    page = ui.go("topo")
    ui.reload_state()
    page.evaluate("HA.ACT.show({id: %d})" % lab["Host"])
    text = page.locator("#panel").text_content()
    for part in ("SMART-Fehler", "ZFS-Pool", "degraded", "61 °C", "Xeon E-2236", "12 Kerne", "64 GB", "4000 GB"):
        assert part in text, part


def test_geraet_zeigt_verlauf_und_wechselt_den_zeitraum(ui, lab):
    for mem in (40, 44):
        ui.app.api.post("/api/report", json={"host": "host", "device_id": lab["Host"], "interval_min": 5, "mem_pct": mem, "load": {"pct": 7}})
    page = ui.go("topo")
    ui.reload_state()
    page.evaluate("HA.ACT.show({id: %d})" % lab["Host"])
    page.wait_for_function("document.querySelector('#mx') && !document.querySelector('#mx').textContent.includes('Lade')")
    assert page.locator("#mx svg").count() >= 1 or "zu wenige Werte" in page.locator("#mx").text_content()
    page.click('#panel button[data-act="mxRange"][data-r="7d"]')
    page.wait_for_function("document.querySelector('#panel button[data-r=\"7d\"]').getAttribute('aria-pressed') === 'true'")
    page.wait_for_function("!document.querySelector('#mx').textContent.includes('Lade')")


def test_schwellwerte_allgemein_und_je_geraet(ui, lab):
    ui.app.api.post("/api/report", json={"host": "host", "device_id": lab["Host"], "interval_min": 5, "mem_pct": 50,
                                          "disks": [{"mount": "/", "used_pct": 60, "size_gb": 100}]})
    page = ui.go("patch")
    page.click('button[data-act="thEdit"]')
    page.fill("#panel [name=mem_warn]", "40")
    page.click("#panel button[type=submit]")
    page.wait_for_function("HA.S.settings.th_mem_warn === '40'")
    page.wait_for_function("document.querySelector('#main').textContent.includes('Arbeitsspeicher zu 50 % belegt')")
    page.evaluate("HA.ACT.show({id: %d})" % lab["Host"])
    page.click('#panel button[data-act="thEdit"]')
    page.fill("#panel [name=disk_warn]", "55")
    page.click("#panel button[type=submit]")
    page.wait_for_function("id => ((HA.S.devices.find(d => d.id === id).meta || {}).thresholds || {}).disk_warn === 55", arg=lab["Host"])
    page.wait_for_selector("#panel .lv.warn:has-text('60 % von 100 GB')")
    ui.app.api.post("/api/settings/save", json={"th_mem_warn": "0"})
    ui.app.api.put(f"/api/devices/{lab['Host']}/thresholds", json={})


def test_wartung_setzen_und_problem_quittieren(ui, lab):
    ui.app.api.post("/api/report", json={"host": "nas", "device_id": lab["NAS"], "interval_h": 24, "updates": {"total": 0},
                                          "health": {"pools": [{"name": "tank", "kind": "zfs", "state": "DEGRADED"}]}})
    page = ui.go("patch")
    page.wait_for_selector('button[data-act="patchAck"][data-key="pool:tank"]')
    page.click('button[data-act="patchAck"][data-key="pool:tank"]')
    page.wait_for_selector(".svcnote.acked:has-text('quittiert')")
    assert page.locator('button[data-act="patchAck"][data-key="pool:tank"]').get_attribute("data-on") == "0"
    page.evaluate("HA.ACT.show({id: %d})" % lab["NAS"])
    page.click('#panel button[data-act="maint"][data-h="4"]')
    page.wait_for_selector("#panel :text('in Wartung bis')")
    page.click('#panel button[data-act="maint"][data-h="0"]')
    page.wait_for_function("id => !(HA.S.devices.find(d => d.id === id).meta || {}).maint_until", arg=lab["NAS"])


def test_update_per_klick_auftrag_anlegen_und_zurueckziehen(ui, lab):
    ui.app.api.post("/api/report", json={"host": "pc", "device_id": lab["PC"], "interval_min": 5, "can": {"update": True, "reboot": True},
                                          "updates": {"total": 3, "security": 1, "manager": "apt", "packages": [{"name": "openssl", "security": True}]}})
    page = ui.go("patch")
    page.click('button[data-act="jobAsk"][data-id="%d"][data-a="update"]' % lab["PC"])
    assert "3 Pakete, davon 1 Sicherheit" in page.locator("#panel").text_content()
    page.check("#panel [name=reboot]")
    page.click("#panel button[type=submit]")
    page.wait_for_selector("#main .svcnote:has-text('wartet auf die nächste Meldung')")
    assert page.locator('button[data-act="jobAsk"][data-id="%d"]' % lab["PC"]).count() == 0      # solange einer läuft, kein zweiter
    job = ui.app.api.get(f"/api/jobs?device_id={lab['PC']}").json()["jobs"][0]
    assert (job["action"], job["reboot"], job["status"]) == ("update", True, "pending")
    page.click('button[data-act="jobCancel"]')
    page.wait_for_selector('button[data-act="jobAsk"][data-id="%d"][data-a="update"]' % lab["PC"])


def test_syslog_einschalten_und_ansehen(ui, lab):
    page = ui.go("system")
    page.check("#syslogcf [name=syslog_enabled]")
    page.fill("#syslogcf [name=syslog_port]", "45514")
    page.select_option("#syslogcf [name=syslog_min_sev]", "3")
    page.click("#syslogcf button")
    page.wait_for_function("HA.S.settings.syslog_enabled === '1' && HA.S.settings.syslog_min_sev === '3' && HA.S.settings.syslog_port === '45514'")
    page = ui.go("monitor")
    page.click('button[data-act="syslogOpen"]')
    page.wait_for_selector("#panel #syslogf")
    assert "Zeilen aufgehoben" in page.locator("#panel").text_content()
    page.evaluate("HA.ACT.show({id: %d})" % lab["Firewall"])
    page.click('#panel button[data-act="syslogOpen"]')
    page.wait_for_selector("#panel h2:has-text('Syslog: Firewall')")
    ui.app.api.post("/api/settings/save", json={"syslog_enabled": "0", "syslog_port": "514", "syslog_min_sev": "4"})


def test_geraeteliste_gruppieren_taggen_sammeln_und_zum_patchstand(ui, lab):
    ui.app.api.post("/api/report", json={"host": "pc", "device_id": lab["PC"], "interval_h": 24,
                                          "updates": {"total": 5, "security": 2, "manager": "apt", "reboot": True}})
    page = ui.go("devices")
    page.wait_for_selector(".dvgroup")
    assert page.locator(".dvr").count() >= 6
    assert "Updates · 2 Sicherheit" in page.locator('.dvr[data-id="%d"]' % lab["PC"]).text_content()
    # gruppieren nach Bereich: die Firewall steht unter Netzwerk
    page.click('button[data-act="devGroup"][data-g="area"]')
    assert page.locator('.dvgroup:has(.dvgt b:text-is("Netzwerk")) .dvr[data-id="%d"]' % lab["Firewall"]).count() == 1
    # ein Gerät taggen
    page.click('.dvr[data-id="%d"] button[data-act="devTags"]' % lab["NAS"])
    page.fill("#tagf [name=tags]", "Backup, Produktiv")
    page.click("#tagf button[type=submit]")
    page.wait_for_selector('.dvr[data-id="%d"] .tag:text-is("Backup")' % lab["NAS"])
    # zwei Geräte wählen und gemeinsam Tag und eigenen Bereich setzen
    for name in ("Host", "PC"):
        page.check('.dvr[data-id="%d"] input[type=checkbox]' % lab[name])
    assert "2 gewählt" in page.locator(".dvbulk").text_content()
    page.click('.dvbulk button[data-what="tags"]')
    page.fill("#bulkf [name=add]", "Produktiv")
    page.click("#bulkf button[type=submit]")
    page.wait_for_function("ids => ids.every(i => ((HA.S.devices.find(d => d.id === i).meta || {}).tags || []).includes('Produktiv'))", arg=[lab["Host"], lab["PC"]])
    page.click('.dvbulk button[data-what="area"]')
    page.fill("#bulkf [name=area]", "Büro")
    page.click("#bulkf button[type=submit]")
    page.wait_for_selector('.dvgroup:has(.dvgt b:text-is("Büro")) .dvr[data-id="%d"]' % lab["PC"])
    page.click('button[data-act="devSelNone"]')
    # nach Tag filtern: drei Geräte tragen „Produktiv“
    page.click('.dvtags button[data-tag="Produktiv"]')
    page.wait_for_function("document.querySelectorAll('.dvr').length === 3")
    page.click('button[data-act="devGroup"][data-g="tag"]')
    assert page.locator('.dvgroup:has(.dvgt .tag:text-is("Backup")) .dvr').count() == 1
    page.click('.dvtags button[data-act="devTag"][data-tag=""]')
    # vom Gerät zum Patchstand dieses Geräts
    page.click('.dvr[data-id="%d"] button[data-act="devPatch"]' % lab["PC"])
    page.wait_for_function("HA.st.view === 'patch'")
    page.wait_for_selector("#main .pill:has-text('nur PC')")
    assert page.locator("#main table.t tbody tr").count() == 1
    page.click('button[data-act="patchAll"]')
    page.wait_for_function("document.querySelectorAll('#main table.t tbody tr').length > 1")
    ui.app.api.post("/api/devlist/bulk", json={"ids": [lab["Host"], lab["PC"], lab["NAS"]], "tags": [], "area_own": ""})


def test_auffrischen_haelt_die_stelle_und_der_stift_oeffnet_das_formular(browser, app, lab, ui):
    ui = type(ui)(browser, app, 1100, 420)                         # niedriges Fenster: die Listen sind länger als der Bildschirm
    ui.app.api.post("/api/report", json={"host": "pc", "device_id": lab["PC"], "interval_h": 24, "updates": {"total": 1}})
    for view in ("devices", "patch", "tasks", "services"):
        page = ui.go(view)
        page.wait_for_function("!document.querySelector('#main').textContent.includes('Lade')")
        page.evaluate("document.querySelector('#main').insertAdjacentHTML('beforeend', '<div style=\"height:1500px\"></div>'); document.querySelector('#main').scrollTop = 300")
        seen = page.evaluate("""async () => { const m = document.querySelector('#main'); let wiped = false;
            const o = new MutationObserver(() => { if (/Lade/.test(m.textContent) && m.textContent.length < 200) wiped = true; }); o.observe(m, {childList: true, subtree: true});
            await HA.load(true); await new Promise(r => setTimeout(r, 600)); o.disconnect(); return {wiped, top: m.scrollTop}; }""")
        assert not seen["wiped"], f"{view}: Seite wurde beim Auffrischen geleert"
        if view == "devices":                                # die Geräteliste baut sich neu auf und muss die Stelle selbst halten
            assert seen["top"] > 0, f"{view}: springt nach oben"
    page = ui.go("devices")
    page.wait_for_selector(".dvr")
    page.click('.dvr[data-id="%d"] button.dve' % lab["NAS"])
    page.wait_for_selector("#panel form [name=name]")
    assert page.input_value("#panel form [name=name]") == "NAS"
    assert ui.errors == []


def test_ueberwachung_diese_woche_ist_eingeklappt_und_laesst_sich_oeffnen(ui, lab):
    if not ui.app.api.get("/api/monitor").json().get("checks"):
        r = ui.app.api.post("/api/monitor/checks", json={"device_id": lab["NAS"], "name": "Ping", "kind": "ping", "target": "192.168.1.30", "enabled": True})
        assert r.status_code < 300, r.text
    page = ui.go("monitor")
    btn = page.locator('button[data-act="monWeek"]')
    btn.wait_for()
    assert btn.get_attribute("aria-expanded") == "false"
    assert page.locator(".mday").count() == 0 and page.locator("#main .hint:has-text('letzten sieben Tagen')").count() == 0
    btn.click()
    page.wait_for_selector('button[data-act="monWeek"][aria-expanded="true"]')
    assert page.evaluate("localStorage.getItem('homeatlas.monweek')") == "1"
    page.evaluate("HA.load(true)")
    page.wait_for_timeout(400)
    assert page.locator('button[data-act="monWeek"]').get_attribute("aria-expanded") == "true"      # bleibt beim Auffrischen offen
    page.click('button[data-act="monWeek"]')
    page.wait_for_selector('button[data-act="monWeek"][aria-expanded="false"]')


def test_gaeste_ausblenden_und_zurueckholen(ui, lab):
    gid = ui.app.device(name="Handy Besuch", type="smartphone", ip="192.168.1.199", mac="aa:bb:cc:00:00:99", status="online")
    other = ui.app.device(name="Tablet Nachbar", type="tablet", ip="192.168.1.198", status="online")
    page = ui.go("devices")
    page.wait_for_selector('.dvr[data-id="%d"]' % gid)
    for i in (gid, other):
        page.check('.dvr[data-id="%d"] input[type=checkbox]' % i)
    page.click('.dvbulk button[data-what="guest"]')
    page.click("#bulkf button[type=submit]")
    page.wait_for_function("HA.S.guests === 2")
    assert page.evaluate("ids => HA.S.devices.some(d => ids.includes(d.id))", [gid, other]) is False
    page.wait_for_function("id => !document.querySelector('.dvr[data-id=\"' + id + '\"]')", arg=gid)   # die Liste baut sich nach dem Laden neu auf
    page.evaluate("document.querySelector('#tabs [data-view=\"topo\"]').click()")
    assert "Handy Besuch" not in page.locator("#main").text_content()                    # auch in der Topologie weg
    page = ui.go("devices")
    page.click('a[data-act="devGuests"]')
    page.wait_for_selector(".dvr.guest")
    assert page.locator(".dvr.guest").count() == 2 and "aa:bb:cc:00:00:99" in page.locator("#main").text_content()
    page.click('.dvr.guest[data-id="%d"] button[data-act="guestBack"]' % gid)
    page.wait_for_function("id => HA.S.guests === 1 && HA.S.devices.some(d => d.id === id)", arg=gid)
    page.wait_for_function("document.querySelectorAll('.dvr.guest').length === 1")
    page.click('.dvr.guest button[data-act="guestDel"]')                                 # Rückfrage wird im Test bestätigt
    page.wait_for_function("HA.S.guests === 0")
    page.click('button[data-act="devGuests"]')
    page.wait_for_selector('.dvr[data-id="%d"]' % gid)
    ui.app.api.post("/api/devlist/bulk", json={"ids": [gid], "delete": True})


def _verlauf(app, dev_id, key, start_pct, step):
    """Werte der letzten 20 Stunden direkt in die Datenbank schreiben (über die Schnittstelle gibt es nur „jetzt“)."""
    import glob
    import sqlite3
    import time
    db = sqlite3.connect(glob.glob(app.dir.name + "/*.db")[0], timeout=10)
    now = int(time.time())
    db.executemany("INSERT INTO metrics(device_id,key,ts,res,v,vmax) VALUES(?,?,?,?,?,?)",
                   [(dev_id, key, now - (40 - i) * 1800, 0, start_pct + i * step, start_pct + i * step) for i in range(40)])
    db.commit()
    db.close()


def _hover(page, key, frac, done):
    """Zeiger auf den Graphen setzen, bis die Anzeige reagiert. Das Auffrischen alle 15 Sekunden baut das Panel neu auf und
    verwirft dabei die Anzeige unter dem Zeiger – dann hilft nur, den Zeiger noch einmal zu bewegen."""
    for i in range(8):
        svg = page.locator(f'#mx svg.mxsvg[data-key="{key}"]')
        svg.scroll_into_view_if_needed()                      # mit mehreren Kennzahlen liegt der Graph unter dem Bildrand
        box = svg.bounding_box()
        page.mouse.move(box["x"] + box["width"] * (frac + i * 0.004), box["y"] + box["height"] * 0.5)
        try:
            page.wait_for_function(done, timeout=2500)
            return
        except Exception:  # noqa: BLE001 – nächster Versuch
            continue
    raise AssertionError("Graph reagiert nicht auf den Zeiger: " + done)


def test_graph_zeigt_achse_schwelle_wert_zoom_und_vergleich(ui, lab):
    for name in ("Host", "NAS"):
        ui.app.api.post("/api/report", json={"host": name.lower(), "device_id": lab[name], "interval_min": 5, "disks": [{"mount": "/", "used_pct": 80, "size_gb": 100}]})
    _verlauf(ui.app, lab["Host"], "disk:/", 70, 0.4)                # steigt bis knapp unter die Schwelle von 85 %
    _verlauf(ui.app, lab["NAS"], "disk:/", 40, 0.1)
    page = ui.go("topo")
    ui.reload_state()
    page.evaluate("HA.ACT.show({id: %d})" % lab["Host"])
    svg = page.locator('#mx svg.mxsvg[data-key="disk:/"]')
    svg.wait_for()
    assert "Hinweis ab 85 %" in svg.text_content()                  # Schwellwert als Linie mit Beschriftung
    assert svg.locator("text.mxa").count() >= 5                     # Achse: drei Werte, Anfang und Ende
    rest = page.locator("#mx .mxc:has(svg[data-key='disk:/']) .mxr")
    before = rest.text_content()
    _hover(page, 'disk:/', 0.6, "document.querySelector('#mx .mxr.live')")
    assert rest.text_content() != before and "%" in rest.text_content() and ":" in rest.text_content()   # Zeit und Wert unter dem Zeiger
    # Bereich aufziehen zoomt, der Knopf setzt zurück
    svg.scroll_into_view_if_needed()
    box = svg.bounding_box()
    page.mouse.move(box["x"] + box["width"] * 0.35, box["y"] + box["height"] * 0.5)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] * 0.7, box["y"] + box["height"] * 0.5, steps=6)
    page.mouse.up()
    page.wait_for_selector('#mx button[data-act="mxZoomOut"]')
    assert page.evaluate("HA.st.mxZoom.to - HA.st.mxZoom.from") < 20 * 3600
    page.click('#mx button[data-act="mxZoomOut"]')
    page.wait_for_function("!HA.st.mxZoom")
    # zweites Gerät darüberlegen
    page.select_option("#mx select[data-mxcmp]", str(lab["NAS"]))
    page.wait_for_selector('#mx svg.mxsvg[data-key="disk:/"] path.mxcmp')
    _hover(page, 'disk:/', 0.5, "(document.querySelector('#mx .mxr.live') || {textContent: ''}).textContent.includes('NAS')")
    page.evaluate("HA.st.mxCmp = null")


def test_menue_hat_neun_eintraege_und_reiter_fuer_unterseiten(ui, lab):
    page = ui.go("topo")
    visible = page.evaluate("[...document.querySelectorAll('#side button[data-view]')].filter(b => getComputedStyle(b).display !== 'none').map(b => b.dataset.view)")
    assert visible == ["insights", "topo", "devices", "monitor", "services", "patch", "racks", "nets", "system"]
    assert page.locator("#subtabs").is_hidden()                                           # Topologie hat keine Unterseiten
    page = ui.go("backups")                                                                # über Menü „Updates & Backups“ und den Reiter
    assert page.evaluate("document.querySelector('#side button.on').dataset.view") == "patch"
    assert page.locator("#subtabs button.on").text_content() == "Backups"
    assert page.locator("#crumb").text_content() == "Updates & Backups · Backups"
    page = ui.go("finds")
    assert [b.strip() for b in page.locator("#subtabs button").all_text_contents()][:2] == ["Liste", "Funde"]
    gid = ui.app.device(name="Besuch", type="smartphone", ip="192.168.1.197")
    ui.app.api.post("/api/devlist/bulk", json={"ids": [gid], "guest": True})
    ui.reload_state()
    page.click('#subtabs button[data-subview="guests"]')                                   # Gäste: ein Reiter, sobald es welche gibt
    page.wait_for_selector(".dvr.guest")
    assert page.locator("#crumb").text_content() == "Geräte · Gäste"
    page.click('#subtabs button[data-subview="devices"]')
    page.wait_for_function("!document.querySelector('.dvr.guest') && !!document.querySelector('.dvr')")   # die Liste lädt nach
    assert page.locator("#crumb").text_content() == "Geräte · Liste"
    ui.app.api.post("/api/devlist/bulk", json={"ids": [gid], "delete": True})
    page.evaluate("localStorage.removeItem('homeatlas.start')")                           # ohne eigene Wahl öffnet sich die Übersicht
    page.reload()
    page.wait_for_function("window.HA && HA.st.view === 'insights'")
    assert page.locator("#crumb").text_content() == "Übersicht · Lage"


def test_lagebild_zeigt_dringendes_und_laesst_quittieren(ui, lab):
    ui.app.api.post("/api/report", json={"host": "nas", "device_id": lab["NAS"], "interval_h": 24, "updates": {"total": 3, "security": 1, "manager": "apt"},
                                          "health": {"pools": [{"name": "tank", "kind": "zfs", "state": "DEGRADED"}]}})
    page = ui.go("insights")
    page.wait_for_selector(".lb .lbbox.bad")
    assert "Was braucht mich gerade?" in page.locator(".lb h2").text_content()
    assert "tank" in page.locator(".lbbox.bad").text_content()
    assert "1 Rechner mit Sicherheitsupdates" in page.locator(".lb").text_content()
    page.click('.lbbox.bad button[data-act="lbAck"]')
    page.wait_for_function("!document.querySelector('.lb .lbbox.bad')")                    # quittiert: nicht mehr dringend
    page.click('.lb button[data-act="lbGo"][data-view="patch"]')                           # „Einspielen …“ führt zum Patchstand
    page.wait_for_function("HA.st.view === 'patch'")
    ui.app.api.post(f"/api/devices/{lab['NAS']}/ack", json={"key": "pool:tank", "on": False})


def _geo(app):
    """Kleine Geo-Datenbanken ins Datenverzeichnis der Testinstanz legen (statt des Abrufs bei DB-IP)."""
    import json
    from pathlib import Path
    w = pytest.importorskip("mmdb_writer")
    from netaddr import IPSet
    d = Path(app.dir.name) / "geo"
    d.mkdir(exist_ok=True)
    nets = {"140.82.112.0/20": ("DE", 36459, "GitHub, Inc."), "1.1.1.0/24": ("US", 13335, "Cloudflare, Inc."), "101.32.0.0/16": ("SG", 132203, "Tencent"),
            "185.199.108.0/22": ("NL", 54113, "Fastly, Inc.")}
    for kind in ("country", "asn"):
        out = w.MMDBWriter(4)
        for net, (cc, asn, org) in nets.items():
            out.insert_network(IPSet([net]), {"country": {"iso_code": cc}} if kind == "country" else {"autonomous_system_number": asn, "autonomous_system_organization": org})
        out.to_db_file(str(d / f"{kind}.mmdb"))
    (d / "meta.json").write_text(json.dumps({"source": "dbip", "fetched": time.time()}))


def test_verbindungen_weltkarte_liste_und_rueckblick(ui, lab):
    import glob
    import sqlite3
    app = ui.app
    page = ui.go("flows")                                                                  # Reiter unter Überwachung
    assert page.locator("#crumb").text_content() == "Überwachung · Verbindungen"
    page.wait_for_selector(".fwoff")                                                       # ab Werk aus, mit Erklärung
    _geo(app)
    assert app.api.post("/api/flows/config", json={"enabled": True, "no_refresh": True}).status_code == 200
    radarr = app.device(name="radarr", type="container", parent_id=lab["VM Docker"])
    r = app.api.post("/api/report", json={"host": "vm-docker", "device_id": lab["VM Docker"], "interval_min": 5, "conns": [
        {"c": "radarr", "dst": "140.82.121.4", "dport": 443, "proto": "tcp"}, {"c": "radarr", "dst": "140.82.121.5", "dport": 443, "proto": "tcp"},
        {"c": "immich", "dst": "1.1.1.1", "dport": 53, "proto": "udp"}, {"c": "immich", "dst": "101.32.0.9", "dport": 8883, "proto": "tcp"}]})
    assert r.status_code == 200, r.text
    ui.reload_state()
    page = ui.go("flows")
    page.wait_for_selector(".fwmap .fwa.live")
    assert page.locator(".fwmap .fwa:not(.glow)").count() == 2                             # USA und Singapur; Deutschland ist der eigene Standort
    assert page.locator(".fwmap .fwp").count() >= 2                                        # Datenpunkte laufen die Bögen entlang
    on_arc = page.evaluate("""() => { const p = document.querySelector('.fwmap .fwp').getBoundingClientRect(), m = document.querySelector('.fwmap').getBoundingClientRect();
        return p.left >= m.left && p.right <= m.right && p.top >= m.top && p.bottom <= m.bottom; }""")
    assert on_arc                                                                          # … und zwar auf der Karte, nicht irgendwo daneben
    assert page.locator(".fwg").count() == 2
    first = page.locator(".fwg", has_text="radarr")
    assert "auf VM Docker" in first.text_content() and "GitHub, Inc." in first.text_content() and "+1" in first.text_content()   # zwei Adressen, eine Zeile
    assert "MQTT" in page.locator(".fwg", has_text="immich").text_content()
    page.click('.fwchip[data-cc="SG"]')                                                    # Land wählen: Liste folgt, Karte bleibt
    page.wait_for_function("document.querySelectorAll('.fwg').length === 1 && document.querySelector('.fwchip.on')")
    assert page.locator(".fwmap .fwa:not(.glow)").count() == 2 and page.locator(".fwmap .fwa.dim:not(.glow)").count() == 1
    page.click('.fwmap .fwd[data-cc="SG"]', force=True)                                    # derselbe Schalter auf der Karte hebt die Auswahl auf
    page.wait_for_function("document.querySelectorAll('.fwg').length === 2")
    db = sqlite3.connect(glob.glob(app.dir.name + "/*.db")[0], timeout=10)                 # Rückblick: gestern lief mehr
    hour = int(time.time() // 3600) * 3600
    db.executemany("INSERT INTO flows(res,hour,device_id,owner,dst,dport,proto,cc,asn,org,bytes,conns,first,last) VALUES(0,?,?,'',?,443,'tcp',?,?,?,?,?,?,?)",
                   [(hour - h * 3600, radarr, "185.199.108.153", "NL", 54113, "Fastly, Inc.", 5_000_000 * (h % 4 + 1), 3, hour - h * 3600, hour - h * 3600 + 900) for h in range(2, 20)])
    db.commit()
    db.close()
    page.click('[data-act="flowRange"][data-range="24h"]')
    page.wait_for_selector(".fwtl button")
    assert page.locator(".fwtl button").count() == 24
    assert "Fastly, Inc." in page.locator(".fwg", has_text="radarr").text_content()
    assert page.locator(".fwmap .fwa.live").count() == 0 and page.locator(".fwmap .fwp").count() == 0   # im Rückblick läuft nichts
    assert page.locator(".fwmap .fwa.draw").count() >= 1                                   # die Bögen zeichnen sich einmal
    page.locator(".fwtl button:not(.nil)").first.click()                                   # eine Stunde herausgreifen
    page.wait_for_selector(".fwtl button.on")
    assert page.locator(".fwg").count() == 1 and "aufheben" in page.locator(".fwtlx").text_content()
    assert "db-ip.com" in page.locator(".fwfoot a").get_attribute("href")                  # Namensnennung der Geo-Daten
    page.click('[data-act="flowConfig"]')                                                  # Einstellungen: MaxMind-Felder nur bei MaxMind
    page.wait_for_selector("#panel form [name=source]")
    assert not page.locator("#panel [name=account]").is_visible()
    page.evaluate("document.querySelector('[data-act=cancel]').click()")
    app.api.post("/api/flows/config", json={"enabled": False})
    app.api.post("/api/devlist/bulk", json={"ids": [radarr], "delete": True})
