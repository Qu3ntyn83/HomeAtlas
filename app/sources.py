"""Abfragen ins Internet für den Patchstand – jede Quelle einzeln schaltbar, ab Werk aus.

  endoflife.date   Bis wann bekommt ein Betriebssystem noch Updates?            (Einstellung src_endoflife)
  Container-Registry  Gibt es zum Tag eines Images ein neueres Abbild?           (Einstellung src_registry)

Beide laufen höchstens einmal am Tag in einem eigenen Thread. Übertragen werden nur Produktnamen
(„debian“) bzw. Image-Namen und Tags, keine Gerätedaten.
"""
import datetime
import json
import re
import threading
import urllib.error
import urllib.request

from . import db, updates

DAY = 86400
EOL_WARN_DAYS = 90
_lock = threading.Lock()
WIN_BUILDS = {"26200": "11-25h2", "26100": "11-24h2", "22631": "11-23h2", "22621": "11-22h2", "22000": "11-21h2", "19045": "10-22h2"}


def enabled(key):
    return str(db.setting(key) or "0") == "1"


def _get_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "HomeAtlas"})
    with urllib.request.urlopen(req, timeout=timeout) as r:          # mit den Proxy-Einstellungen der Umgebung: es geht ins Internet
        return json.loads(r.read().decode())


# ---------------------------------------------------------------- endoflife.date
def eol_match(os_name):
    """Betriebssystem-Text → (Produkt bei endoflife.date, Zyklus) oder None."""
    s = (os_name or "").lower()
    if not s:
        return None
    m = re.search(r"pve-manager/(\d+)", s) or re.search(r"proxmox(?: ve| virtual environment)?\s+(\d+)", s)
    if m:
        return "proxmox-ve", m.group(1)
    m = re.search(r"windows server\s+(\d{4})", s)
    if m:
        return "windows-server", m.group(1)
    m = re.search(r"windows 1[01].*?10\.0\.(\d{5})", s)
    if m and m.group(1) in WIN_BUILDS:
        return "windows", WIN_BUILDS[m.group(1)] + ("-e" if "enterprise" in s or "education" in s else "-w")
    for pat, product in ((r"ubuntu\s+(\d+\.\d+)", "ubuntu"), (r"debian[^0-9]*(\d+)", "debian"), (r"raspbian[^0-9]*(\d+)", "debian"),
                         (r"alpine[^0-9]*(\d+\.\d+)", "alpine"), (r"rocky[^0-9]*(\d+)", "rocky-linux"), (r"alma[^0-9]*(\d+)", "almalinux"),
                         (r"red hat enterprise linux[^0-9]*(\d+)", "rhel"), (r"fedora[^0-9]*(\d+)", "fedora"),
                         (r"opensuse leap[^0-9]*(\d+\.\d+)", "opensuse"), (r"opnsense[^0-9]*(\d+\.\d+)", "opnsense")):
        m = re.search(pat, s)
        if m:
            return product, m.group(1)
    return None


def eol_lookup(product, cycle, cycles, today=None):
    """Aus der Zyklusliste von endoflife.date den Stand für einen Zyklus lesen."""
    today = today or datetime.date.today()
    c = next((x for x in cycles if str(x.get("cycle")).lower() == str(cycle).lower()), None)
    if not c:
        return None
    eol = c.get("eol")
    out = {"product": product, "cycle": str(c.get("cycle")), "latest": c.get("latest"), "eol": None, "days": None, "ended": False}
    if isinstance(eol, str):
        try:
            d = datetime.date.fromisoformat(eol)
            out.update(eol=eol, days=(d - today).days, ended=d < today)
        except ValueError:
            pass
    elif eol is True:
        out["ended"] = True
    return out


def eol_problems(meta, now=None):
    """[(schlüssel, stufe, text)] aus meta.eol."""
    e = (meta or {}).get("eol")
    if not e:
        return []
    name = f"{e['product']} {e['cycle']}"
    if e.get("ended"):
        return [("eol", "bad", f"{name} bekommt keine Updates mehr" + (f" (seit {e['eol']})" if e.get("eol") else ""))]
    if e.get("days") is not None and e["days"] < EOL_WARN_DAYS:
        return [("eol", "warn", f"{name} bekommt nur noch {e['days']} Tage Updates (bis {e['eol']})")]
    return []


def run_endoflife(fetch=None):
    fetch = fetch or (lambda product: _get_json(f"https://endoflife.date/api/{product}.json"))
    cache, n, err = {}, 0, ""
    for d in db.q("SELECT id, os, meta FROM devices"):
        meta = dict(d.get("meta") or {})
        m = eol_match((meta.get("report") or {}).get("os") or d.get("os"))
        new = None
        if m:
            if m[0] not in cache:
                try:
                    cache[m[0]] = fetch(m[0])
                except Exception as e:  # noqa: BLE001
                    cache[m[0]] = None
                    err = f"{m[0]}: {e}"
            if cache[m[0]] is None:
                continue                                   # Abruf fehlgeschlagen: alten Stand behalten
            new = eol_lookup(m[0], m[1], cache[m[0]])
            n += 1 if new else 0
        if new != meta.get("eol"):
            if new:
                meta["eol"] = new
            else:
                meta.pop("eol", None)
            db.update("devices", d["id"], {"meta": meta})
    return f"{n} Systeme zugeordnet" + (f" · Fehler bei {err}" if err else "")


# ---------------------------------------------------------------- Container-Registry
def parse_image(ref):
    """'nginx' → ('registry-1.docker.io', 'library/nginx', 'latest'). None bei Abbildern ohne Registry-Bezug oder mit festem Digest."""
    ref = (ref or "").strip()
    if not ref or "@" in ref or ref.startswith("sha256:"):
        return None
    name, tag = ref, "latest"
    last = ref.rsplit("/", 1)[-1]
    if ":" in last:
        name, tag = ref.rsplit(":", 1)
    first, _, rest = name.partition("/")
    if rest and ("." in first or ":" in first or first == "localhost"):
        registry, repo = first, rest
    else:
        registry, repo = "registry-1.docker.io", name if "/" in name else "library/" + name
    if registry in ("docker.io", "index.docker.io"):
        registry = "registry-1.docker.io"
    return registry, repo, tag


ACCEPT = ", ".join(("application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json",
                    "application/vnd.oci.image.manifest.v1+json", "application/vnd.docker.distribution.manifest.v2+json"))


def remote_digest(registry, repo, tag, opener=urllib.request.urlopen, timeout=12):
    """Digest des Tags in der Registry (Kopfzeile Docker-Content-Digest). Holt bei 401 anonym ein Token, wie es die Registry verlangt."""
    url = f"https://{registry}/v2/{repo}/manifests/{tag}"

    def head(token=None):
        req = urllib.request.Request(url, method="HEAD", headers={"Accept": ACCEPT, "User-Agent": "HomeAtlas",
                                                                  **({"Authorization": "Bearer " + token} if token else {})})
        with opener(req, timeout=timeout) as r:
            return r.headers.get("Docker-Content-Digest")

    try:
        return head()
    except urllib.error.HTTPError as e:
        if e.code != 401:
            raise
        auth = e.headers.get("WWW-Authenticate") or ""
        parts = dict(re.findall(r'(\w+)="([^"]*)"', auth))
        if not auth.lower().startswith("bearer") or not parts.get("realm"):
            raise
        q = "&".join(f"{k}={urllib.request.quote(parts[k], safe='')}" for k in ("service", "scope") if parts.get(k))
        req = urllib.request.Request(parts["realm"] + ("?" + q if q else ""), headers={"User-Agent": "HomeAtlas"})
        with opener(req, timeout=timeout) as r:
            tok = json.loads(r.read().decode())
        return head(tok.get("token") or tok.get("access_token"))


def run_registry(digest=remote_digest, limit=80):
    """Für jeden Container mit bekanntem Image den Digest des Tags vergleichen. Ergebnis landet bei den Updates des Geräts."""
    cache, newer, checked, failed = {}, 0, 0, 0
    for d in db.q("SELECT id, name, meta FROM devices WHERE type='container'"):
        meta = d.get("meta") or {}
        ref, local = meta.get("image"), meta.get("digests") or []
        p = parse_image(ref)
        if not p or not local:                             # selbst gebaut oder auf einen Digest festgelegt: nichts zu vergleichen
            if any(u.get("source") == "registry" for u in meta.get("updates") or []):
                updates.record(d["id"], "registry", [])
            continue
        if p not in cache:
            if len(cache) >= limit:
                continue
            try:
                cache[p] = digest(*p)
            except Exception:  # noqa: BLE001 – private Registry, Tag gelöscht, kein Netz
                cache[p] = None
                failed += 1
        remote = cache[p]
        if not remote:
            continue
        checked += 1
        new = remote not in local
        newer += new
        short = lambda x: (x or "").split(":")[-1][:12]    # noqa: E731
        updates.record(d["id"], "registry", [{"key": "registry:image", "title": f"Image {p[1].removeprefix('library/')}:{p[2]}",
                                              "installed": short(local[0]), "latest": short(remote), "available": new}])
    return f"{checked} Container geprüft, {newer} mit neuerem Image" + (f", {failed} Images nicht abrufbar" if failed else "")


# ---------------------------------------------------------------- Ablauf
JOBS = {"src_endoflife": ("endoflife.date", run_endoflife), "src_registry": ("Container-Registry", run_registry)}


def run(key):
    """Eine Quelle jetzt abfragen (auch aus der Oberfläche). Schreibt Zeit und Ergebnis in die Einstellungen."""
    label, fn = JOBS[key]
    with _lock:
        try:
            res = fn()
        except Exception as e:  # noqa: BLE001
            res = "Fehler: " + str(e)
        db.x("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key + "_last", json.dumps({"at": db.now(), "result": res}, ensure_ascii=False)))
    return res


def status():
    out = {}
    for key, (label, _) in JOBS.items():
        try:
            last = json.loads(db.setting(key + "_last") or "{}")
        except ValueError:
            last = {}
        out[key] = {"label": label, "enabled": enabled(key), "last": last.get("at"), "result": last.get("result")}
    return out


def tick():
    """Vom Planer im Minutentakt: fällige Quellen in einem eigenen Thread abfragen, damit der Planer nicht wartet."""
    due = [k for k, v in status().items() if v["enabled"] and db.now() - (v["last"] or 0) > DAY]
    if due and not _lock.locked():
        threading.Thread(target=lambda: [run(k) for k in due], daemon=True).start()
