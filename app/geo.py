"""Land und Betreiber zu einer Adresse – aus einer lokalen Datenbank, nie per Online-Abfrage.

Zwei Quellen zur Wahl (Einstellung geo_source):

  dbip      DB-IP Lite, ohne Konto, monatlich neu, Lizenz CC BY 4.0 (Namensnennung auf der Seite).
  maxmind   GeoLite2 Country und ASN, braucht Konto-Nummer und Lizenzschlüssel von MaxMind.

Geladen werden je eine Länder- und eine Betreiber-Datenbank im MMDB-Format nach data/geo. Der Abruf ist die
einzige Verbindung ins Internet und läuft höchstens alle 30 Tage; übertragen wird dabei nichts über das eigene Netz.
"""
import base64
import gzip
import io
import ipaddress
import json
import tarfile
import threading
import time
import urllib.error
import urllib.request

from . import db, vault

KINDS = ("country", "asn")
MAX_AGE = 30 * 86400
MAX_BYTES = 120 * 1024 * 1024
CREDIT = {"dbip": {"text": "IP Geolocation by DB-IP", "url": "https://db-ip.com"},
          "maxmind": {"text": "Enthält GeoLite2-Daten von MaxMind", "url": "https://www.maxmind.com"}}
_lock = threading.Lock()
_readers = {}                    # kind → (Reader, mtime)
_cache = {}                      # ip → Ergebnis; geleert, wenn eine Datenbank neu geladen wird
STATUS = {"error": "", "running": False}


def _dir():
    return db.DATA / "geo"


def _file(kind):
    return _dir() / f"{kind}.mmdb"


def _meta():
    return _dir() / "meta.json"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):          # Weiterleitungen selbst verfolgen: die Anmeldung darf nicht zum Speicheranbieter mitgehen
        return None


def _fetch(url, auth=None, timeout=120):
    """Datei holen. Mit Anmeldung nur an die erste Adresse; eine Weiterleitung (MaxMind → Speicher) wird ohne sie abgerufen."""
    hdr = {"User-Agent": "HomeAtlas"}
    for _ in range(4):
        req = urllib.request.Request(url, headers=dict(hdr, **({"Authorization": auth} if auth else {})))
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as r:
                data = r.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise RuntimeError("Datei ist unerwartet groß")
                return data
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                url, auth = e.headers["Location"], None
                continue
            raise
    raise RuntimeError("zu viele Weiterleitungen")


def _unpack(raw):
    """Aus .mmdb.gz oder .tar.gz die MMDB-Datei holen."""
    if raw[:2] != b"\x1f\x8b":
        return raw
    plain = gzip.decompress(raw)
    if plain[257:262] == b"ustar":
        with tarfile.open(fileobj=io.BytesIO(plain)) as t:
            for m in t.getmembers():
                if m.isfile() and m.name.endswith(".mmdb"):
                    return t.extractfile(m).read()
        raise RuntimeError("Archiv enthält keine MMDB-Datei")
    return plain


def _check(blob):
    if b"\xab\xcd\xefMaxMind.com" not in blob[-131072:]:
        raise RuntimeError("Das ist keine MMDB-Datenbank")
    return blob


def _dbip_urls(kind, now=None):
    t = time.gmtime(now or time.time())
    months = [(t.tm_year, t.tm_mon), (t.tm_year - (t.tm_mon == 1), t.tm_mon - 1 or 12)]      # Monatsanfang: die neue Datei fehlt manchmal noch
    return [f"https://download.db-ip.com/free/dbip-{kind}-lite-{y}-{m:02d}.mmdb.gz" for y, m in months]


def config():
    st = db.settings()
    return {"source": st.get("geo_source") if st.get("geo_source") in CREDIT else "dbip",
            "account": (st.get("geo_mm_account") or "").strip(), "key": vault.unseal(st.get("geo_mm_key") or "")}


def download(fetch=_fetch, now=None):
    """Beide Datenbanken der gewählten Quelle holen. Liefert einen Text fürs Protokoll, wirft bei Fehlern."""
    cfg = config()
    blobs = {}
    if cfg["source"] == "maxmind":
        if not cfg["account"] or not cfg["key"]:
            raise RuntimeError("Für MaxMind fehlen Konto-Nummer oder Lizenzschlüssel")
        auth = "Basic " + base64.b64encode(f"{cfg['account']}:{cfg['key']}".encode()).decode()
        for kind, ed in (("country", "GeoLite2-Country"), ("asn", "GeoLite2-ASN")):
            try:
                blobs[kind] = _check(_unpack(fetch(f"https://download.maxmind.com/geoip/databases/{ed}/download?suffix=tar.gz", auth)))
            except urllib.error.HTTPError as e:
                raise RuntimeError("MaxMind lehnt die Anmeldung ab – Konto-Nummer und Lizenzschlüssel prüfen" if e.code in (401, 403)
                                   else f"MaxMind antwortet mit HTTP {e.code}") from None
    else:
        for kind in ("country", "asn"):
            err = None
            for url in _dbip_urls(kind, now):
                try:
                    blobs[kind] = _check(_unpack(fetch(url)))
                    break
                except urllib.error.HTTPError as e:
                    err = f"DB-IP antwortet mit HTTP {e.code}"
            if kind not in blobs:
                raise RuntimeError(err or "DB-IP nicht erreichbar")
    _dir().mkdir(parents=True, exist_ok=True)
    with _lock:
        for kind, blob in blobs.items():
            tmp = _file(kind).with_suffix(".tmp")
            tmp.write_bytes(blob)
            tmp.replace(_file(kind))
        _meta().write_text(json.dumps({"source": cfg["source"], "fetched": now or time.time()}))
        _close()
    return f"{CREDIT[cfg['source']]['text'].replace('IP Geolocation by ', '').replace('Enthält GeoLite2-Daten von ', '')}: Länder und Betreiber geladen"


def _close():
    for r, _ in _readers.values():
        try:
            r.close()
        except Exception:  # noqa: BLE001
            pass
    _readers.clear()
    _cache.clear()


def meta():
    try:
        return json.loads(_meta().read_text())
    except (OSError, ValueError):
        return {}


def status():
    m, cfg = meta(), config()
    have = all(_file(k).exists() for k in KINDS)
    return {"ready": have, "source": cfg["source"], "loaded_source": m.get("source") if have else None, "fetched": m.get("fetched") if have else None,
            "account": cfg["account"], "has_key": bool(cfg["key"]), "error": STATUS["error"], "running": STATUS["running"],
            "credit": CREDIT.get(m.get("source") if have else cfg["source"])}


def _reader(kind):
    import maxminddb
    f = _file(kind)
    try:
        mt = f.stat().st_mtime
    except OSError:
        return None
    cur = _readers.get(kind)
    if not cur or cur[1] != (str(f), mt):
        with _lock:
            if cur:
                _close()
            _readers[kind] = (maxminddb.open_database(str(f)), (str(f), mt))
    return _readers[kind][0]


def public(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return a.is_global and not a.is_multicast


def lookup(ip):
    """{'cc': 'DE', 'asn': 3320, 'org': 'Deutsche Telekom AG'} – fehlende Angaben fehlen. Ohne Datenbank: {}."""
    if ip in _cache:
        return _cache[ip]
    out = {}
    try:
        r = _reader("country")
        rec = r.get(ip) if r else None
        if isinstance(rec, dict):
            c = rec.get("country") or rec.get("registered_country") or {}
            cc = c.get("iso_code") or rec.get("country_code")
            if cc:
                out["cc"] = str(cc).upper()[:2]
        r = _reader("asn")
        rec = r.get(ip) if r else None
        if isinstance(rec, dict):
            if rec.get("autonomous_system_number"):
                out["asn"] = int(rec["autonomous_system_number"])
            if rec.get("autonomous_system_organization"):
                out["org"] = str(rec["autonomous_system_organization"])[:80]
    except Exception as e:  # noqa: BLE001 – eine kaputte Datenbank darf die Erfassung nicht anhalten
        STATUS["error"] = f"Geo-Datenbank nicht lesbar: {e}"
        return {}
    if len(_cache) > 50000:
        _cache.clear()
    _cache[ip] = out
    return out


def refresh(force=False, fetch=_fetch):
    """Laden, wenn nichts da ist, die Quelle gewechselt wurde oder der Stand älter als 30 Tage ist."""
    st = status()
    due = force or not st["ready"] or st["loaded_source"] != st["source"] or time.time() - (st["fetched"] or 0) > MAX_AGE
    if not due or STATUS["running"]:
        return None
    STATUS["running"] = True
    try:
        res = download(fetch)
        STATUS["error"] = ""
        return res
    except Exception as e:  # noqa: BLE001
        STATUS["error"] = str(e) if isinstance(e, RuntimeError) else \
            f"Der Download-Server ist nicht erreichbar ({e.reason})" if isinstance(e, urllib.error.URLError) else f"Abruf fehlgeschlagen: {e}"
        STATUS["tried"] = time.time()
        return None
    finally:
        STATUS["running"] = False


def tick():
    """Vom Planer: nur wenn die Erfassung eingeschaltet ist; nach einem Fehler frühestens nach sechs Stunden wieder."""
    if str(db.setting("flows_enabled") or "0") != "1" or time.time() - STATUS.get("tried", 0) < 6 * 3600:
        return
    st = status()
    if not st["ready"] or st["loaded_source"] != st["source"] or time.time() - (st["fetched"] or 0) > MAX_AGE:
        threading.Thread(target=refresh, daemon=True, name="geo").start()
