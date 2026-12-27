"""Anbindungen: SNMP-Switches."""
import re
import shutil
import subprocess


from .. import db, vault  # noqa: F401
from .base import *  # noqa: F401,F403
from .proxmox import *  # noqa: F401,F403
from .docker import *  # noqa: F401,F403


# ------------------------------------------------------------------ SNMP
def _walk(host, community, oid):
    r = subprocess.run(["snmpwalk", "-v2c", "-c", community, "-t", "2", "-r", "1", "-OQn", host, oid],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        err = [ln for ln in (r.stderr or "").splitlines() if ln.strip() and not ln.startswith("Created directory")]
        msg = err[-1].strip() if err else "SNMP-Fehler"
        if "Timeout" in msg or "No Response" in msg:
            msg = (f"Keine SNMP-Antwort von {host}. Ist SNMP v2c am Gerät aktiv, stimmt die Community, und darf "
                   f"der HomeAtlas-Host abfragen (Zugriffsliste am Gerät, UDP 161)?")
        raise RuntimeError(msg[:300])
    return parse_walk(r.stdout, oid)


def parse_walk(text, oid):
    out, pre = {}, "." + oid.lstrip(".") + "."
    for ln in text.splitlines():
        if " = " not in ln:
            continue
        k, v = ln.split(" = ", 1)
        if k.startswith(pre) and "No Such" not in v:
            out[k[len(pre):]] = v.strip().strip('"')
    return out


def speed_label(mbps):
    try:
        m = int(mbps)
    except (TypeError, ValueError):
        return "1G"
    for lim, lab in ((40000, "40G"), (25000, "25G"), (10000, "10G"), (5000, "5G"), (2500, "2.5G"), (1000, "1G")):
        if m >= lim:
            return lab
    return "100M"


# WLAN-Schnittstellen am Namen: Access Points (UniFi, OpenWrt) melden ihre SSIDs als Ethernet (ifType 6) mit Namen wie wifi1ap4.
WIFI_NAME = re.compile(r"^(wifi|ath|wlan|wl|ra|rai|rax|apcli|vwire)\d", re.I)


def is_wifi(name):
    return bool(WIFI_NAME.match(name or ""))


def build_ifaces(w):
    """w: dict der Walk-Ergebnisse → Portliste. Getrennt vom Abruf, damit es testbar bleibt."""
    locport = w.get("lldp_loc", {})
    neigh = {}
    for idx, name in w.get("lldp_name", {}).items():
        parts = idx.split(".")
        if len(parts) >= 2:
            neigh[parts[1]] = {"neighbor": name, "neighbor_port": w.get("lldp_port", {}).get(idx, "")}
    name2lldp = {v: k for k, v in locport.items()}
    ifaces = []
    for idx, name in w.get("name", {}).items():
        typ = w.get("type", {}).get(idx, "6")
        if not (typ in ("6", "117", "62", "69") or "ethernet" in typ.lower()):   # Ethernet, GbE, Fast Ethernet
            continue
        wifi = is_wifi(name)
        oper = w.get("oper", {}).get(idx, "")
        n = neigh.get(idx) or neigh.get(name2lldp.get(name, "-")) or {}
        ifaces.append({"idx": int(idx), "name": name, "alias": w.get("alias", {}).get(idx, ""),
                       "up": oper in ("1", "up") or oper.startswith("up"),
                       "speed": speed_label(w.get("speed", {}).get(idx)), "pvid": w.get("pvid", {}).get(idx),
                       **({"wifi": True} if wifi else {}), **n})
    return sorted(ifaces, key=lambda i: i["idx"])


STAT_OIDS = {"in": "1.3.6.1.2.1.31.1.1.1.6", "out": "1.3.6.1.2.1.31.1.1.1.10", "ein": "1.3.6.1.2.1.2.2.1.14", "eout": "1.3.6.1.2.1.2.2.1.20",
             "din": "1.3.6.1.2.1.2.2.1.13", "dout": "1.3.6.1.2.1.2.2.1.19", "admin": "1.3.6.1.2.1.2.2.1.7",
             "poe": "1.3.6.1.2.1.105.1.1.1.6", "poe_budget": "1.3.6.1.2.1.105.1.3.1.1.2", "poe_used": "1.3.6.1.2.1.105.1.3.1.1.4"}
# Paketzähler, nur für WLAN-Schnittstellen abgefragt: ohne sie lässt sich keine Fehlerquote bilden. Erst 64 Bit, sonst 32 Bit.
PKT_OIDS = {"pin": ("1.3.6.1.2.1.31.1.1.1.7", "1.3.6.1.2.1.2.2.1.11"), "pout": ("1.3.6.1.2.1.31.1.1.1.11", "1.3.6.1.2.1.2.2.1.17")}
SPEED_MBPS = {"100M": 100, "1G": 1000, "2.5G": 2500, "5G": 5000, "10G": 10000, "25G": 25000, "40G": 40000}
# Fehler je Abgleich (Kabel), Fehlerquote in Prozent (WLAN), Auslastung in Prozent, PoE-Budget in Prozent
PORT_TH = {"port_err": 100, "port_err_wifi": 2, "port_util": 90, "poe_util": 90}
WIFI_MIN_PKTS = 1000              # darunter sagt eine Quote nichts aus (Leerlauf, ein einzelner Client am Rand der Reichweite)


def _de(n):
    return f"{n:,}".replace(",", ".")


def wifi_error_rate(cur, old):
    """Schlechtere der beiden Richtungen als (prozent, fehler, pakete, richtung) oder None, wenn Zähler fehlen oder zu wenig lief."""
    worst = None
    for e, p, word in (("eout", "pout", "gesendeten"), ("ein", "pin", "empfangenen")):
        if None in (cur.get(e), cur.get(p), old.get(e), old.get(p)) or cur[e] < old[e] or cur[p] < old[p]:
            continue
        err, total = cur[e] - old[e], cur[p] - old[p] + cur[e] - old[e]
        if total >= WIFI_MIN_PKTS and (worst is None or err / total > worst[0] / 100):
            worst = (err / total * 100, err, total, word)
    return worst


def _num(v):
    try:
        return int(str(v).split()[0])
    except (TypeError, ValueError, IndexError):
        return None


def port_stats(w, ifaces, prev, now, linked=None, th=None):
    """Zähler eines Abgleichs gegen den vorigen rechnen. Gibt (ifaces mit Werten, neuer Zählerstand, Probleme, PoE) zurück.

    prev: {"ts": zeit, "ports": {idx: {in, out, err, up}}} vom letzten Abgleich oder None.
    Kabelports melden ab th["port_err"] neuen Fehlern. WLAN-Schnittstellen verlieren im Normalbetrieb Pakete (Clients am Rand
    der Reichweite, Stromsparen), dort zählt die Fehlerquote je Richtung ab th["port_err_wifi"] Prozent.
    linked: {portname: name der Gegenstelle} für Ports, an denen laut Doku etwas hängt.
    Probleme: [(schlüssel, stufe, text)]. Ein Zähler, der kleiner geworden ist (Neustart, Überlauf), wird übersprungen.
    """
    th = {**PORT_TH, **(th or {})}
    linked = linked or {}
    dt = now - prev["ts"] if prev and prev.get("ts") else 0
    old = (prev or {}).get("ports") or {}
    stat, probs = {"ts": now, "ports": {}}, []
    poe_on = {idx.split(".")[-1] for idx, v in (w.get("poe") or {}).items() if str(v).split("(")[0].strip() in ("3", "deliveringPower")}
    for i in ifaces:
        k = str(i["idx"])
        cur = {"in": _num((w.get("in") or {}).get(k)), "out": _num((w.get("out") or {}).get(k)),
               "err": sum(_num((w.get(x) or {}).get(k)) or 0 for x in ("ein", "eout")), "up": bool(i.get("up"))}
        if i.get("wifi"):
            cur.update({x: _num((w.get(x) or {}).get(k)) for x in ("pin", "pout")},
                       ein=_num((w.get("ein") or {}).get(k)) or 0, eout=_num((w.get("eout") or {}).get(k)) or 0)
        stat["ports"][k] = cur
        adm = str((w.get("admin") or {}).get(k, "1")).split("(")[0].strip()
        i["admin"] = adm in ("1", "up")
        if w.get("poe"):
            i["poe"] = k in poe_on
        o = old.get(k)
        peer = linked.get(i["name"]) or i.get("neighbor")
        label = f"Port {i['name']}" + (f" ({i['alias']})" if i.get("alias") else "") + (f" zu {peer}" if peer else "")
        if o and dt >= 30:
            for d in ("in", "out"):
                if cur[d] is not None and o.get(d) is not None and cur[d] >= o[d]:
                    i[d + "_bps"] = round((cur[d] - o[d]) * 8 / dt)
            if cur["err"] >= (o.get("err") or 0):
                i["err"] = cur["err"] - (o.get("err") or 0)
            mbps = SPEED_MBPS.get(i.get("speed"))
            if mbps and (i.get("in_bps") is not None or i.get("out_bps") is not None):
                i["util"] = round(max(i.get("in_bps") or 0, i.get("out_bps") or 0) / (mbps * 1e6) * 100, 1)
            rate = wifi_error_rate(cur, o) if i.get("wifi") else None
            if rate:
                i["err_pct"] = round(rate[0], 1)
            if i.get("wifi"):
                if rate and th["port_err_wifi"] and rate[0] >= th["port_err_wifi"]:
                    probs.append((f"port:err:{i['name']}", "warn", f"{label}: {f'{rate[0]:.1f}'.replace('.', ',')} % Übertragungsfehler seit dem letzten Abgleich "
                                  f"({_de(rate[1])} von {_de(rate[2])} {rate[3]} Paketen)"))
            elif th["port_err"] and (i.get("err") or 0) >= th["port_err"]:
                probs.append((f"port:err:{i['name']}", "warn", f"{label}: {i['err']} Übertragungsfehler seit dem letzten Abgleich"))
            if th["port_util"] and (i.get("util") or 0) >= th["port_util"]:
                probs.append((f"port:util:{i['name']}", "warn", f"{label} ist zu {i['util']:.0f} % ausgelastet"))
        # Link weg an einem Port, an dem laut Doku etwas hängt: gilt, bis der Link zurück ist
        if not cur["up"] and i["admin"] and i["name"] in linked and o and (o.get("up") or o.get("lost")):
            cur["lost"] = True
            probs.append((f"port:down:{i['name']}", "bad", f"{label} hat keinen Link mehr"))
    poe = None
    budget = sum(_num(v) or 0 for v in (w.get("poe_budget") or {}).values())
    if budget:
        used = sum(_num(v) or 0 for v in (w.get("poe_used") or {}).values())
        poe = {"budget_w": budget, "used_w": used, "pct": round(used / budget * 100)}
        if th["poe_util"] and poe["pct"] >= th["poe_util"]:
            probs.append(("port:poe", "warn", f"PoE-Budget zu {poe['pct']} % belegt ({used} von {budget} W)"))
    seen, uniq = set(), []
    for p in probs:
        if p[0] not in seen:
            seen.add(p[0])
            uniq.append(p)
    return ifaces, stat, uniq, poe


def port_problems(meta):
    return [tuple(p) for p in (meta or {}).get("port_problems") or []]


def sync_snmp(integ):
    if not shutil.which("snmpwalk"):
        raise RuntimeError("snmpwalk ist nicht installiert")
    c = integ["config"]
    host, com = c["host"], c.get("community") or db.setting("snmp_community")
    oids = {"sys": "1.3.6.1.2.1.1", "name": "1.3.6.1.2.1.31.1.1.1.1", "alias": "1.3.6.1.2.1.31.1.1.1.18",
            "speed": "1.3.6.1.2.1.31.1.1.1.15", "oper": "1.3.6.1.2.1.2.2.1.8", "type": "1.3.6.1.2.1.2.2.1.3"}
    w = {"sys": _walk(host, com, oids["sys"])}
    for k, o in oids.items():                       # nicht jedes Gerät kennt jede Tabelle (Drucker, PDUs)
        if k != "sys":
            try:
                w[k] = _walk(host, com, o)
            except RuntimeError:
                w[k] = {}
    if not w["name"]:                               # ohne ifXTable: Namen aus ifDescr
        try:
            w["name"] = _walk(host, com, "1.3.6.1.2.1.2.2.1.2")
        except RuntimeError:
            pass
    for k, o in {"pvid": "1.3.6.1.2.1.17.7.1.4.5.1.1", "lldp_name": "1.0.8802.1.1.2.1.4.1.1.9",
                 "lldp_port": "1.0.8802.1.1.2.1.4.1.1.7", "lldp_loc": "1.0.8802.1.1.2.1.3.7.1.3"}.items():
        try:
            w[k] = _walk(host, com, o)
        except Exception:
            w[k] = {}
    ifaces = build_ifaces(w)
    for k, o in STAT_OIDS.items():
        try:
            w[k] = _walk(host, com, o) if ifaces else {}
        except Exception:
            w[k] = {}
    if any(i.get("wifi") for i in ifaces):
        for k, pair in PKT_OIDS.items():
            for o in pair:
                try:
                    w[k] = _walk(host, com, o)
                except Exception:
                    w[k] = {}
                if w[k]:
                    break
    sysname, descr = w["sys"].get("5.0", ""), w["sys"].get("1.0", "")
    dev = db.one("SELECT * FROM devices WHERE id=?", (integ.get("device_id") or 0,)) or \
        db.one("SELECT * FROM devices WHERE ip=?", (host,))
    if not dev:
        did = db.insert("devices", {"name": sysname or host, "ip": host, "type": "switch", "vlan_id": vlan_for_ip(host)})
        dev = db.one("SELECT * FROM devices WHERE id=?", (did,))
    db.update("integrations", integ["id"], {"device_id": dev["id"]})
    now = db.now()
    old_meta = dev["meta"] or {}
    linked = {}
    for ln in db.q("SELECT l.a_id, l.b_id, l.a_port, l.b_port, a.name an, b.name bn FROM links l JOIN devices a ON a.id=l.a_id JOIN devices b ON b.id=l.b_id "
                   "WHERE l.a_id=? OR l.b_id=?", (dev["id"], dev["id"])):
        port, peer = (ln["a_port"], ln["bn"]) if ln["a_id"] == dev["id"] else (ln["b_port"], ln["an"])
        if port:
            linked[port] = peer
    st = db.settings()
    th = {k: v for k, v in ((k, _num(st.get("th_" + k))) for k in PORT_TH) if v is not None}
    ifaces, stat, probs, poe = port_stats(w, ifaces, old_meta.get("ifstat"), now, linked, th)
    meta = {**old_meta, "ifaces": ifaces, "sysdescr": descr, "ifstat": stat, "port_problems": [list(p) for p in probs]}
    if poe:
        meta["poe"] = poe
    else:
        meta.pop("poe", None)
    cur = {k: t for k, lvl, t in probs}
    told = set(old_meta.get("port_told") or [])
    from .. import alarm, metrics, monitor
    if not alarm.in_maintenance(dev, now):
        for k in sorted(set(cur) - told):
            monitor.queue(f"🔌 {dev['name']}: {cur[k]}", monitor.area_of(dev), "down")
        meta["port_told"] = sorted(cur)
    if meta.get("report_ack"):
        ack = {k: v for k, v in meta["report_ack"].items() if not k.startswith("port:") or k in cur}
        meta["report_ack"] = ack
        if not ack:
            meta.pop("report_ack")
    with db.conn() as c_:                              # Verlauf nur für Ports, an denen laut Doku oder LLDP etwas hängt
        rows = [(dev["id"], f"port:{i['name']}:{d}", int(now), 0, round(i[d + "_bps"] / 1e6, 3), round(i[d + "_bps"] / 1e6, 3))
                for i in ifaces if (i["name"] in linked or i.get("neighbor")) for d in ("in", "out") if i.get(d + "_bps") is not None][:metrics.MAX_KEYS]
        if rows:
            c_.executemany("INSERT INTO metrics(device_id,key,ts,res,v,vmax) VALUES(?,?,?,?,?,?)", rows)
    upd = {"meta": meta, "status": "online", "last_seen": now}
    if not dev.get("hostname") and sysname:
        upd["hostname"] = sysname
    if not dev.get("model") and descr:
        upd["model"] = descr[:60]
    db.update("devices", dev["id"], upd)
    made = apply_lldp(dev["id"], ifaces)
    label = sysname or descr[:40] or host
    if not ifaces:
        return f"{label} · antwortet, meldet aber keine Netzwerk-Ports"
    return f"{label} · {len(ifaces)} Ports, {sum(1 for i in ifaces if i.get('neighbor'))} LLDP-Nachbarn, {made} neue Kabel" + \
        (f" · {len(probs)} auffällig" if probs else "") + (f" · PoE {poe['used_w']}/{poe['budget_w']} W" if poe else "")


def apply_lldp(dev_id, ifaces):
    made = 0
    for i in ifaces:
        nb = (i.get("neighbor") or "").strip()
        if not nb:
            continue
        short = nb.split(".")[0]
        other = db.one("SELECT id FROM devices WHERE id<>? AND (lower(name) IN (lower(?),lower(?)) OR "
                       "lower(hostname) IN (lower(?),lower(?)))", (dev_id, nb, short, nb, short))
        if not other:
            continue
        ex = db.one("SELECT id FROM links WHERE (a_id=? AND b_id=? AND ifnull(a_port,'') IN ('',?)) OR "
                    "(a_id=? AND b_id=? AND ifnull(b_port,'') IN ('',?))",
                    (dev_id, other["id"], i["name"], other["id"], dev_id, i["name"]))
        if ex:
            db.update("links", ex["id"], {"speed": i["speed"]})
            continue
        db.insert("links", {"a_id": dev_id, "b_id": other["id"], "a_port": i["name"],
                            "b_port": i.get("neighbor_port") or "", "speed": i["speed"], "source": "snmp"})
        made += 1
    return made

# Alles aus diesem Modul steht den anderen Teilen der Anbindungen per "from .x import *" zur Verfügung, auch die Helfer mit Unterstrich.
__all__ = [n for n in dir() if not n.startswith("__")]
