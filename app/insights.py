"""Read-only infrastructure analytics."""
from collections import defaultdict, deque
from fastapi import APIRouter, HTTPException
from . import db, types

router = APIRouter(prefix="/api/insights", tags=["insights"])

def dashboard(devices, discoveries):
    ips = defaultdict(list)
    statuses = defaultdict(int)
    for d in devices:
        statuses[d.get("status") or "unknown"] += 1
        ip = (d.get("ip") or "").strip()
        if ip:
            ips[ip].append(d["id"])
    return {"devices": len(devices), "statuses": dict(statuses),
            "pending_discoveries": sum(d.get("state") == "pending" for d in discoveries),
            "duplicate_ips": [{"ip": ip, "device_ids": ids} for ip, ids in sorted(ips.items()) if len(ids) > 1]}

# Verbindungsarten, über die kein Gerät erreichbar wird: Datenabfragen und rein logische Beziehungen
NO_PATH = {"api", "mqtt", "logical", "matter"}


def impact(device_id, devices, links, base=lambda t: t):
    """Was fällt aus, wenn ein Gerät ausfällt?

    Mit aus fällt alles, was darauf läuft. Die Verbindung verliert, wer ohne das Gerät
    keinen Weg mehr zum Internetzugang (ersatzweise Router oder Firewall) hat.
    Ohne so einen Ausgangspunkt bleiben nur die direkt angeschlossenen Geräte als Hinweis.
    """
    by_id = {d["id"]: d for d in devices}
    if device_id not in by_id:
        raise HTTPException(404, "Device not found")
    children = defaultdict(list)
    for d in devices:
        if d.get("parent_id") in by_id and by_id[d["parent_id"]].get("type") != "group":
            children[d["parent_id"]].append(d["id"])
    seen = {device_id}
    queue = deque([device_id])
    while queue:
        for child in children[queue.popleft()]:
            if child not in seen:
                seen.add(child)
                queue.append(child)
    edges = defaultdict(set)
    for link in links:
        a, b = link["a_id"], link["b_id"]
        if a in by_id and b in by_id and a != b and link.get("kind") not in NO_PATH:
            edges[a].add(b)
            edges[b].add(a)
    neighbors = set()
    for i in seen:
        neighbors |= edges[i]
    neighbors -= seen
    # Was auf einem Gerät läuft, hängt an dessen Netz
    for parent, kids in children.items():
        for kid in kids:
            edges[parent].add(kid)
            edges[kid].add(parent)

    def reach(start, blocked):
        found = set(start) - blocked
        todo = deque(found)
        while todo:
            for n in edges[todo.popleft()]:
                if n not in found and n not in blocked:
                    found.add(n)
                    todo.append(n)
        return found

    kinds = {d["id"]: base(d.get("type") or "") for d in devices}
    roots = [i for i, k in kinds.items() if k == "internet"] or [i for i, k in kinds.items() if k in ("router", "firewall")]
    out = {"device_id": device_id, "contained_device_ids": sorted(seen - {device_id}), "root_ids": sorted(roots)}
    if not roots:
        return {**out, "mode": "neighbors", "possible_network_impact_ids": sorted(neighbors),
                "still_connected_ids": [], "unassessed": 0,
                "basis": "Containment and direct links; no internet access, router or firewall documented"}
    before = reach(roots, set())
    after = reach(roots, seen)
    return {**out, "mode": "paths", "possible_network_impact_ids": sorted(before - after - seen),
            "still_connected_ids": sorted(neighbors & after), "unassessed": len(set(by_id) - before - seen),
            "roots_down": all(r in seen for r in roots),
            "basis": "Containment and documented paths to the internet access; not a verified service dependency graph"}

@router.get("/dashboard")
def get_dashboard():
    with db.conn() as c:
        c.execute("BEGIN")
        devices = [dict(r) for r in c.execute("SELECT id, ip, status FROM devices WHERE coalesce(guest,0)=0")]
        discoveries = [dict(r) for r in c.execute("SELECT state FROM discoveries")]
    return dashboard(devices, discoveries)

@router.get("/impact/{device_id}")
def get_impact(device_id: int):
    with db.conn() as c:
        c.execute("BEGIN")
        devices = [dict(r) for r in c.execute("SELECT id, parent_id, type FROM devices")]
        links = [dict(r) for r in c.execute("SELECT a_id, b_id, kind FROM links")]
    return impact(device_id, devices, links, types.base)


@router.get("/history")
def get_history(limit: int = 100, before_id: int | None = None):
    import json
    limit = max(1, min(limit, 500))
    rows = db.q("SELECT * FROM infrastructure_history WHERE (? IS NULL OR id < ?) ORDER BY id DESC LIMIT ?", (before_id, before_id, limit))
    for row in rows:
        for field in ("before_value", "after_value"):
            row[field] = json.loads(row[field]) if row[field] is not None else None
    return {"events": rows, "next_before_id": rows[-1]["id"] if len(rows) == limit else None}
