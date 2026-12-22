"""Protokoll: was HomeAtlas an anderen Systemen geändert hat und wer es ausgelöst hat.

Erfasst werden ausgehende Schreibzugriffe (DNS-Einträge, DHCP-Reservierungen …) sowie
das Anlegen und Löschen von API-Schlüsseln. Lesende Abfragen stehen hier nicht.
"""
import contextvars
import json

from fastapi import APIRouter

from . import db

ACTOR = contextvars.ContextVar("homeatlas_actor", default="system")
KEEP = 5000
router = APIRouter()


def init():
    db.x("""CREATE TABLE IF NOT EXISTS audit_log(
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, actor TEXT, target TEXT, action TEXT,
        detail TEXT, ok INTEGER DEFAULT 1, error TEXT)""")


def record(target, action, detail=None, ok=True, error=""):
    """target: betroffenes System ('OPNsense fw01'), action: was getan wurde, detail: die Werte ohne Geheimnisse."""
    try:
        db.x("INSERT INTO audit_log(ts,actor,target,action,detail,ok,error) VALUES(?,?,?,?,?,?,?)",
             (db.now(), ACTOR.get(), target, action, json.dumps(detail or {}, ensure_ascii=False), 1 if ok else 0, (error or "")[:500]))
        db.x("DELETE FROM audit_log WHERE id <= (SELECT max(id) FROM audit_log) - ?", (KEEP,))
    except Exception as e:  # noqa: BLE001 – das Protokoll darf die eigentliche Aktion nie verhindern
        print("audit:", e, flush=True)


class track:
    """with audit.track('Pi-hole', 'DNS-Eintrag anlegen', {...}): …  – schreibt Erfolg oder Fehler."""
    def __init__(self, target, action, detail=None):
        self.args = (target, action, detail)

    def __enter__(self):
        return self

    def __exit__(self, et, ev, tb):
        record(*self.args, ok=et is None, error="" if et is None else str(getattr(ev, "detail", ev)))
        return False


@router.get("/api/audit")
def get_audit(limit: int = 100, before_id: int | None = None):
    limit = max(1, min(limit, 500))
    rows = db.q("SELECT * FROM audit_log WHERE (? IS NULL OR id < ?) ORDER BY id DESC LIMIT ?", (before_id, before_id, limit))
    for r in rows:
        try:
            r["detail"] = json.loads(r["detail"] or "{}")
        except ValueError:
            r["detail"] = {}
    return {"events": rows, "next_before_id": rows[-1]["id"] if len(rows) == limit else None}
