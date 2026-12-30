"""SQLite-Speicher für HomeAtlas. Eine Verbindung pro Aufruf, WAL-Modus."""
import json
import os
import sqlite3
import time
from pathlib import Path

from . import vault



def env(key, default=""):
    """Umgebungsvariable HOMEATLAS_<key>; das frühere LABVIS_<key> gilt weiter."""
    return os.environ.get("HOMEATLAS_" + key) or os.environ.get("LABVIS_" + key) or default


DATA = Path(env("DATA", "/data"))
DB = DATA / "homeatlas.db"
_OLD = DATA / "labvis.db"
if not DB.exists() and _OLD.exists():                 # Umbenennung LabVis → HomeAtlas: Datenbank übernehmen
    for ext in ("", "-wal", "-shm"):
        if Path(str(_OLD) + ext).exists():
            Path(str(_OLD) + ext).rename(str(DB) + ext)

SCHEMA = """
CREATE TABLE IF NOT EXISTS vlans(
  id INTEGER PRIMARY KEY, vid INTEGER, name TEXT NOT NULL, subnet TEXT, gateway TEXT,
  color TEXT DEFAULT '#58a6ff', note TEXT, scan INTEGER DEFAULT 0, last_scan REAL);
CREATE TABLE IF NOT EXISTS racks(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, units INTEGER DEFAULT 24, location TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS devices(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, type TEXT DEFAULT 'other', model TEXT, os TEXT,
  ip TEXT, mac TEXT, vendor TEXT, hostname TEXT, url TEXT, icon TEXT, note TEXT,
  vlan_id INTEGER, parent_id INTEGER, x REAL, y REAL,
  status TEXT DEFAULT 'unknown', last_seen REAL,
  rack_id INTEGER, rack_u INTEGER, rack_height INTEGER DEFAULT 1, room TEXT, memo TEXT, memo_show INTEGER DEFAULT 0,
  source TEXT DEFAULT 'manual', ext_id TEXT, integration_id INTEGER,
  ports TEXT DEFAULT '[]', meta TEXT DEFAULT '{}', guest INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS links(
  id INTEGER PRIMARY KEY, a_id INTEGER NOT NULL, b_id INTEGER NOT NULL, a_port TEXT, b_port TEXT,
  speed TEXT DEFAULT '1G', vlan_id INTEGER, trunk INTEGER DEFAULT 0, kind TEXT DEFAULT 'cable',
  note TEXT, source TEXT DEFAULT 'manual');
CREATE TABLE IF NOT EXISTS discoveries(
  id INTEGER PRIMARY KEY, ip TEXT, mac TEXT, vendor TEXT, hostname TEXT, vlan_id INTEGER,
  ports TEXT DEFAULT '[]', http TEXT DEFAULT '{}', snmp TEXT DEFAULT '{}', guess TEXT DEFAULT '{}',
  first_seen REAL, last_seen REAL, state TEXT DEFAULT 'pending');
CREATE TABLE IF NOT EXISTS integrations(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, name TEXT, device_id INTEGER, config TEXT DEFAULT '{}',
  enabled INTEGER DEFAULT 1, last_sync REAL, last_status TEXT);
CREATE TABLE IF NOT EXISTS scans(
  id INTEGER PRIMARY KEY, network TEXT, started REAL, finished REAL, hosts INTEGER DEFAULT 0,
  new INTEGER DEFAULT 0, status TEXT, log TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS wlans(
  id INTEGER PRIMARY KEY, ssid TEXT NOT NULL, vlan_id INTEGER, band TEXT, security TEXT, note TEXT, aps TEXT DEFAULT '[]');
CREATE TABLE IF NOT EXISTS opn_cache(
  integration_id INTEGER PRIMARY KEY, data TEXT, fetched REAL);
CREATE TABLE IF NOT EXISTS types(
  key TEXT PRIMARY KEY, label TEXT, icon TEXT, area TEXT, base TEXT, rules TEXT, hidden INTEGER DEFAULT 0, sort INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS navlinks(
  id INTEGER PRIMARY KEY, grp TEXT, label TEXT NOT NULL, url TEXT NOT NULL, icon TEXT, sort INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS floors(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, sort INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS rooms(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, floor_id INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE, pw TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'admin', created REAL, last_login REAL);
CREATE TABLE IF NOT EXISTS names(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, rtype TEXT, value TEXT, source TEXT, integration_id INTEGER,
  meta TEXT DEFAULT '{}', seen REAL);
CREATE TABLE IF NOT EXISTS services(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, host TEXT, url TEXT, icon TEXT, device_id INTEGER, note TEXT,
  pinned INTEGER DEFAULT 1, sort INTEGER DEFAULT 0, source TEXT DEFAULT 'manual', meta TEXT DEFAULT '{}');
CREATE TABLE IF NOT EXISTS reports(
  id INTEGER PRIMARY KEY, device_id INTEGER, host TEXT, ips TEXT, received REAL, data TEXT);
CREATE TABLE IF NOT EXISTS syslog(
  id INTEGER PRIMARY KEY, ts REAL NOT NULL, ip TEXT, device_id INTEGER, sev INTEGER, app TEXT, msg TEXT);
CREATE INDEX IF NOT EXISTS syslog_dev ON syslog(device_id, id);
CREATE TABLE IF NOT EXISTS jobs(
  id INTEGER PRIMARY KEY, device_id INTEGER NOT NULL, action TEXT NOT NULL, status TEXT NOT NULL, created REAL, sent REAL, finished REAL,
  rc INTEGER, output TEXT, by TEXT, reboot INTEGER DEFAULT 0, snapshot TEXT, secret TEXT);
CREATE TABLE IF NOT EXISTS metrics(
  device_id INTEGER NOT NULL, key TEXT NOT NULL, ts INTEGER NOT NULL, res INTEGER NOT NULL DEFAULT 0, v REAL, vmax REAL);
CREATE INDEX IF NOT EXISTS metrics_dev ON metrics(device_id, key, ts);
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, note TEXT, device_id INTEGER, area TEXT, due REAL, every_days INTEGER DEFAULT 0,
  done_at REAL, last_done REAL, last_by TEXT, created REAL, created_by TEXT, told REAL);
CREATE TABLE IF NOT EXISTS backup_jobs(
  id INTEGER PRIMARY KEY, integration_id INTEGER, source TEXT, kind TEXT DEFAULT 'job', key TEXT, label TEXT, device_id INTEGER,
  manual INTEGER DEFAULT 0, last_ok REAL, last_try REAL, last_status TEXT, count INTEGER, pct INTEGER, told TEXT, seen REAL);
CREATE TABLE IF NOT EXISTS sessions(
  token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, created REAL, expires REAL, ua TEXT);
"""

JSON_COLS = {"ports", "meta", "http", "snmp", "guess", "config", "aps", "rules"}
LIST_COLS = {"ports", "aps"}
COLUMNS = {
    "vlans": ["vid", "name", "subnet", "gateway", "color", "note", "scan"],
    "racks": ["name", "units", "location", "note"],
    "devices": ["name", "type", "model", "os", "ip", "mac", "vendor", "hostname", "url", "icon", "note", "room", "memo", "memo_show",
                "vlan_id", "parent_id", "x", "y", "status", "last_seen", "rack_id", "rack_u", "rack_height",
                "source", "ext_id", "integration_id", "ports", "meta", "guest"],
    "links": ["a_id", "b_id", "a_port", "b_port", "speed", "vlan_id", "trunk", "kind", "note", "source", "wlan_id"],
    "wlans": ["ssid", "vlan_id", "band", "security", "note", "aps"],
    "navlinks": ["grp", "label", "url", "icon", "sort"],
    "floors": ["name", "sort"],
    "rooms": ["name", "floor_id", "note"],
    "integrations": ["kind", "name", "device_id", "config", "enabled"],
}
DEFAULTS = {"scan_interval_min": "60", "sync_interval_min": "15", "snmp_community": "public",
            "title": "HomeAtlas", "notify_url": "", "dns_domain": "",
            "backup_enabled": "1", "backup_hour": "3", "backup_keep": "14",
            "src_endoflife": "0", "src_registry": "0",
            # Schwellwerte des Patchstands; 0 schaltet eine Prüfung ab
            "th_disk_warn": "85", "th_disk_bad": "92", "th_temp_warn": "80", "th_temp_bad": "95", "th_dtemp_warn": "55", "th_dtemp_bad": "65",
            "th_wear_warn": "90", "th_mem_warn": "0", "th_load_warn": "0",
            "th_port_err": "100", "th_port_err_wifi": "2", "th_port_util": "90", "th_poe_util": "90",
            # Syslog-Empfang: ab Werk aus; Stufe 4 = Warnung und schlimmer aufheben, Stufe 2 = Kritisch und schlimmer melden
            # Verbindungen ins Internet: ab Werk aus
            "flows_enabled": "0", "flows_interval": "60", "flows_days": "90",
            "syslog_enabled": "0", "syslog_port": "514", "syslog_min_sev": "4", "syslog_alert_sev": "2", "syslog_days": "7", "syslog_patterns": ""}


def conn():
    DATA.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA busy_timeout=30000")
    return c


def init():
    with conn() as c:
        c.executescript(SCHEMA)
        init_history(c)
        if 'wlan_id' not in [r[1] for r in c.execute("PRAGMA table_info(links)")]:
            c.execute("ALTER TABLE links ADD COLUMN wlan_id INTEGER")
        if 'room' not in [r[1] for r in c.execute("PRAGMA table_info(devices)")]:
            c.execute("ALTER TABLE devices ADD COLUMN room TEXT")
        if 'guest' not in [r[1] for r in c.execute("PRAGMA table_info(devices)")]:
            c.execute("ALTER TABLE devices ADD COLUMN guest INTEGER DEFAULT 0")          # Gast: gehört nicht zum Haushalt, überall ausgeblendet
        if 'memo' not in [r[1] for r in c.execute("PRAGMA table_info(devices)")]:
            c.execute("ALTER TABLE devices ADD COLUMN memo TEXT")
            c.execute("ALTER TABLE devices ADD COLUMN memo_show INTEGER DEFAULT 0")
        if 'role' not in [r[1] for r in c.execute("PRAGMA table_info(users)")]:
            c.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'admin'")
        if 'sso' not in [r[1] for r in c.execute("PRAGMA table_info(users)")]:
            c.execute("ALTER TABLE users ADD COLUMN sso INTEGER NOT NULL DEFAULT 0")     # Konto stammt aus dem Login-Portal
        if 'via' not in [r[1] for r in c.execute("PRAGMA table_info(sessions)")]:
            c.execute("ALTER TABLE sessions ADD COLUMN via TEXT")                        # 'sso' bei Anmeldung über das Login-Portal
        c.execute("UPDATE settings SET value='HomeAtlas' WHERE key='title' AND value='LabVis'")   # alter Standardtitel
        for k, v in DEFAULTS.items():
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))


def _dec(row):
    d = dict(row)
    for k in JSON_COLS & d.keys():
        try:
            d[k] = json.loads(d[k]) if d[k] else ([] if k in LIST_COLS else {})
        except (TypeError, ValueError):
            d[k] = [] if k in LIST_COLS else {}
    if isinstance(d.get("config"), dict):                 # Zugangsdaten liegen verschlüsselt in der Datenbank
        d["config"] = vault.unseal_cfg(d["config"])
    return d


def _enc(v):
    return json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v


def q(sql, params=()):
    with conn() as c:
        return [_dec(r) for r in c.execute(sql, params).fetchall()]


def one(sql, params=()):
    r = q(sql, params)
    return r[0] if r else None


def x(sql, params=()):
    with conn() as c:
        return c.execute(sql, tuple(_enc(p) for p in params)).lastrowid


SEALED = ("integrations", "notifiers")          # Tabellen, deren config Zugangsdaten enthält


def _sealed(table, col, value):
    return vault.seal_cfg(value) if table in SEALED and col == "config" else value


def seal_existing():
    """Bestehende Klartext-Zugangsdaten einmalig verschlüsseln (läuft bei jedem Start, ändert nur Klartext)."""
    n = 0
    with conn() as c:
        for table in SEALED:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                continue
            for r in c.execute(f"SELECT id, config FROM {table}").fetchall():
                try:
                    cfg = json.loads(r["config"] or "{}")
                except ValueError:
                    continue
                new = vault.seal_cfg(cfg)
                if new != cfg:
                    c.execute(f"UPDATE {table} SET config=? WHERE id=?", (json.dumps(new, ensure_ascii=False), r["id"]))
                    n += 1
    return n


def insert(table, data):
    cols = [k for k in data if k in COLUMNS.get(table, data.keys())] if table in COLUMNS else list(data)
    sql = f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})"
    return x(sql, [_sealed(table, k, data[k]) for k in cols])


def update(table, rid, data):
    cols = [k for k in data if table not in COLUMNS or k in COLUMNS[table]]
    if not cols:
        return
    x(f"UPDATE {table} SET {','.join(k + '=?' for k in cols)} WHERE id=?", [_sealed(table, k, data[k]) for k in cols] + [rid])


def setting(key, default=None):
    r = one("SELECT value FROM settings WHERE key=?", (key,))
    return r["value"] if r else DEFAULTS.get(key, default)


def settings():
    return {r["key"]: r["value"] for r in q("SELECT * FROM settings")}


def delete_device(did):
    """Löscht ein Gerät samt Kindern und Verbindungen. Ein Bereich (Typ group) gibt seine Geräte nur frei."""
    me = one("SELECT type FROM devices WHERE id=?", (did,))
    if me and me["type"] == "group":
        x("UPDATE devices SET parent_id=NULL, x=NULL, y=NULL WHERE parent_id=?", (did,))
    for ch in q("SELECT id FROM devices WHERE parent_id=?", (did,)):
        delete_device(ch["id"])
    x("DELETE FROM links WHERE a_id=? OR b_id=?", (did, did))
    for c in q("SELECT id FROM checks WHERE device_id=?", (did,)):      # Checks samt Verlauf des Geräts
        for t in ("check_results", "check_hours", "check_events"):
            x(f"DELETE FROM {t} WHERE check_id=?", (c["id"],))
    x("DELETE FROM checks WHERE device_id=?", (did,))
    x("UPDATE integrations SET device_id=NULL WHERE device_id=?", (did,))
    x("UPDATE services SET device_id=NULL WHERE device_id=?", (did,))
    x("DELETE FROM reports WHERE device_id=?", (did,))
    x("DELETE FROM metrics WHERE device_id=?", (did,))
    x("DELETE FROM jobs WHERE device_id=?", (did,))
    x("UPDATE syslog SET device_id=NULL WHERE device_id=?", (did,))
    x("UPDATE tasks SET device_id=NULL WHERE device_id=?", (did,))
    x("UPDATE backup_jobs SET device_id=NULL, manual=0 WHERE device_id=?", (did,))
    for w in q("SELECT id, aps FROM wlans"):
        if did in (w["aps"] or []):
            update("wlans", w["id"], {"aps": [a for a in w["aps"] if a != did]})
    x("DELETE FROM devices WHERE id=?", (did,))


def now():
    return time.time()


def init_history(c):
    """Record selected infrastructure changes, including writes by connectors."""
    c.execute("""CREATE TABLE IF NOT EXISTS infrastructure_history(
        id INTEGER PRIMARY KEY AUTOINCREMENT, occurred REAL NOT NULL,
        entity TEXT NOT NULL, entity_id INTEGER NOT NULL, action TEXT NOT NULL,
        before_value TEXT, after_value TEXT)""")
    for table, fields in (("devices", ("name", "ip", "status", "parent_id", "vlan_id")),
                          ("links", ("a_id", "b_id", "kind", "vlan_id"))):
        def snapshot(prefix):
            return "json_object(" + ",".join(f"'{f}',{prefix}.{f}" for f in fields) + ")"
        for action in ("INSERT", "UPDATE", "DELETE"):
            before = snapshot("OLD") if action != "INSERT" else "NULL"
            after = snapshot("NEW") if action != "DELETE" else "NULL"
            ident = "OLD.id" if action == "DELETE" else "NEW.id"
            condition = (" WHEN " + " OR ".join(f"OLD.{f} IS NOT NEW.{f}" for f in fields)) if action == "UPDATE" else ""
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS history_{table}_{action.lower()}
                AFTER {action} ON {table}{condition} BEGIN
                INSERT INTO infrastructure_history(occurred,entity,entity_id,action,before_value,after_value)
                VALUES (CAST(strftime('%s','now') AS REAL),'{table}',{ident},'{action.lower()}',{before},{after});
                END""")
