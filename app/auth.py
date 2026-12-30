"""Anmeldung: Benutzerkonten (scrypt-Hash), Sitzungen per HttpOnly-Cookie, Login-Bremse.

Rechte:  read  – alles ansehen
         write – zusätzlich dokumentieren, scannen, Anbindungen pflegen
         admin – zusätzlich Benutzer, Systemeinstellungen, Export/Wiederherstellen

Login-Portal (Forward-Auth, z. B. Authentik): Steht HOMEATLAS_SSO_PROXIES, übernimmt HomeAtlas den Benutzer aus
         X-Authentik-Username, aber nur von diesen Adressen und nur auf Seitenaufrufen (nicht /api/, dort läuft
         im Portal kein Forward-Auth). Konten werden beim ersten Besuch angelegt, das Recht kommt aus den Gruppen.

API-Schlüssel (Authorization: Bearer ha_…) für Skripte und Werkzeuge, nie mit Admin-Rechten:
         report – darf nur Meldungen abliefern (Melder-Skripte auf den Hosts)
         read   – darf alles lesen
         write  – darf zusätzlich dokumentieren und freigegebene Aktionen auslösen
"""
import hashlib
import hmac
import ipaddress
import secrets
import time
from urllib.parse import urlparse

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse

from . import audit, db, vault

COOKIE = "homeatlas_session"
OLD_COOKIE = "labvis_session"          # vor der Umbenennung; wird beim nächsten Anmelden ersetzt
TTL = 30 * 86400
MIN_LEN = 10
PUBLIC = {"/healthz", "/login", "/api/auth/status", "/api/auth/login", "/api/auth/setup"}
ROLES = ("read", "write", "admin")
SELF_SERVICE = {"/api/auth/logout", "/api/auth/password"}          # darf jedes Konto
ADMIN_ONLY = ("/api/auth/users", "/api/auth/keys", "/api/auth/vault", "/api/audit", "/api/export", "/api/restore",
              "/api/settings/save", "/api/backups", "/api/notifiers", "/api/jobs", "/api/flows/config", "/api/flows/geo")
KEY_ROLES = ("report", "read", "write")
KEY_PREFIX = "ha_"
REPORT_PATHS = ("/api/report",)                # was ein Schlüssel mit dem Recht „report“ aufrufen darf (nur POST)
KEY_READ_POST = ("/mcp",)                      # POST-Pfade, die auch ein Lese-Schlüssel nutzen darf (MCP ist JSON-RPC per POST)
SSO_USER = "x-authentik-username"
SSO_GROUPS = "x-authentik-groups"
SSO_LOGOUT = "/outpost.goauthentik.io/sign_out"
_fails = {}          # ip -> [anzahl, gesperrt_bis]
router = APIRouter(prefix="/api/auth")


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${h.hex()}"


def check_pw(pw, stored):
    try:
        _, salt, _ = stored.split("$")
        return hmac.compare_digest(hash_pw(pw, bytes.fromhex(salt)), stored)
    except (ValueError, AttributeError):
        return False


_DUMMY = hash_pw(secrets.token_hex(8))   # gleicher Rechenaufwand bei unbekanntem Benutzer


def _th(token):
    return hashlib.sha256(token.encode()).hexdigest()


def has_users():
    return db.one("SELECT count(*) c FROM users")["c"] > 0


def bootstrap():
    """Erstes Konto aus der Umgebung anlegen (HOMEATLAS_USER / HOMEATLAS_PASSWORD), falls noch keines existiert."""
    pw = db.env("PASSWORD")
    if pw and not has_users():
        db.x("INSERT INTO users(username,pw,role,created) VALUES(?,?,'admin',?)",
             (db.env("USER") or "admin", hash_pw(pw), db.now()))
    db.x("DELETE FROM sessions WHERE expires<?", (db.now(),))
    db.x("""CREATE TABLE IF NOT EXISTS api_keys(
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, prefix TEXT, token_hash TEXT NOT NULL UNIQUE, role TEXT NOT NULL DEFAULT 'read',
        created REAL, created_by TEXT, last_used REAL, expires REAL)""")


def current_user(request):
    tok = request.cookies.get(COOKIE) or request.cookies.get(OLD_COOKIE)
    if not tok:
        return None
    return db.one("SELECT u.id, u.username, u.role FROM sessions s JOIN users u ON u.id=s.user_id "
                  "WHERE s.token_hash=? AND s.expires>?", (_th(tok), db.now()))


def bearer(request):
    h = request.headers.get("authorization") or ""
    return h[7:].strip() if h[:7].lower() == "bearer " else ""


def key_user(token):
    """API-Schlüssel → Konto-ähnlicher Eintrag, None bei unbekanntem oder abgelaufenem Schlüssel."""
    k = db.one("SELECT * FROM api_keys WHERE token_hash=?", (_th(token),)) if token.startswith(KEY_PREFIX) else None
    if not k or (k["expires"] and k["expires"] < db.now()):
        return None
    if db.now() - (k["last_used"] or 0) > 60:
        db.x("UPDATE api_keys SET last_used=? WHERE id=?", (db.now(), k["id"]))
    return {"id": None, "key_id": k["id"], "username": "Schlüssel „" + k["name"] + "“", "role": k["role"]}


def _key_allowed(user, method, path):
    """Fehlertext, wenn der Schlüssel das nicht darf, sonst None."""
    read = method in ("GET", "HEAD", "OPTIONS")
    if path.startswith("/api/auth/") or path.startswith(ADMIN_ONLY):
        return "Mit einem API-Schlüssel nicht möglich"
    if user["role"] == "report":
        return None if method == "POST" and path.startswith(REPORT_PATHS) else "Dieser Schlüssel darf nur Meldungen abliefern"
    if user["role"] == "read" and not read and not (KEY_READ_POST and path.startswith(KEY_READ_POST)):
        return "Dieser Schlüssel hat nur Leserechte"
    return None


def _secure(request):
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https"


def _new_session(request, user_id, via=None):
    tok = secrets.token_urlsafe(32)
    db.x("INSERT INTO sessions(token_hash,user_id,created,expires,ua,via) VALUES(?,?,?,?,?,?)",
         (_th(tok), user_id, db.now(), db.now() + TTL, (request.headers.get("user-agent") or "")[:200], via))
    db.x("UPDATE users SET last_login=? WHERE id=?", (db.now(), user_id))
    return tok


def _set_cookie(request, resp, tok):
    resp.set_cookie(COOKIE, tok, max_age=TTL, httponly=True, samesite="strict", secure=_secure(request), path="/")
    return resp


def _start_session(request, user_id):
    return _set_cookie(request, JSONResponse({"ok": True}), _new_session(request, user_id))


def _sso_trusted(request):
    """Kommt die Anfrage von einem eingetragenen Proxy? Ohne HOMEATLAS_SSO_PROXIES ist SSO aus."""
    peer = request.client.host if request.client else ""
    for item in (x.strip() for x in db.env("SSO_PROXIES").split(",")):
        if not item:
            continue
        if item == peer:
            return True
        try:
            if ipaddress.ip_address(peer) in ipaddress.ip_network(item, strict=False):
                return True
        except ValueError:
            continue
    return False


def _sso_role(groups):
    def names(key):
        return {g.strip().lower() for g in db.env(key).split(",") if g.strip()}
    have = {g.strip().lower() for g in groups.split("|") if g.strip()}
    if have & names("SSO_ADMIN_GROUPS"):
        return "admin"
    if have & names("SSO_WRITE_GROUPS"):
        return "write"
    return "read"


def sso_user(request):
    """Benutzer aus den Kopfzeilen des Login-Portals, angelegt bzw. Recht abgeglichen; sonst None."""
    name = (request.headers.get(SSO_USER) or "").strip()
    if not name or request.url.path.startswith("/api/") or not _sso_trusted(request):
        return None
    if not 2 <= len(name) <= 40:
        return None
    role = _sso_role(request.headers.get(SSO_GROUPS) or "")
    audit.ACTOR.set(name)
    u = db.one("SELECT id, username, role, sso FROM users WHERE username=?", (name,))
    if not u:
        # zufälliges Passwort: das Konto ist nur über das Portal erreichbar
        db.x("INSERT INTO users(username,pw,role,created,sso) VALUES(?,?,?,?,1)", (name, hash_pw(secrets.token_hex(32)), role, db.now()))
        audit.record("HomeAtlas", "Konto aus dem Login-Portal angelegt", {"benutzer": name, "recht": role})
    elif u["sso"] and u["role"] != role:
        db.x("UPDATE users SET role=? WHERE id=?", (role, u["id"]))
        audit.record("HomeAtlas", "Recht aus dem Login-Portal übernommen", {"benutzer": name, "recht": role})
    return db.one("SELECT id, username, role FROM users WHERE username=?", (name,))


def _valid(username, password):
    username = (username or "").strip()
    if not 2 <= len(username) <= 40:
        raise HTTPException(400, "Benutzername: 2 bis 40 Zeichen")
    if len(password or "") < MIN_LEN:
        raise HTTPException(400, f"Das Passwort braucht mindestens {MIN_LEN} Zeichen")
    return username


async def middleware(request: Request, call_next):
    path = request.url.path
    # Schreibzugriffe nur von der eigenen Seite (zusätzlich zum SameSite-Cookie)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and urlparse(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Fremde Herkunft abgelehnt"}, 403)
    if path in PUBLIC or path.startswith("/static/"):
        return await call_next(request)
    token = bearer(request)
    if token:
        ip = request.client.host if request.client else "?"
        n, until = _fails.get(ip, [0, 0])
        if until > time.time():
            return JSONResponse({"detail": "Zu viele Fehlversuche – bitte später erneut"}, 429)
        user = key_user(token)
        if not user:
            n += 1
            _fails[ip] = [n, time.time() + min(900, 30 * 2 ** (n - 5)) if n >= 5 else 0]
            return JSONResponse({"detail": "API-Schlüssel unbekannt oder abgelaufen"}, 401)
        _fails.pop(ip, None)
        err = _key_allowed(user, request.method, path)
        if err:
            return JSONResponse({"detail": err}, 403)
        request.state.user = user
        audit.ACTOR.set(user["username"])
        return await call_next(request)
    user = current_user(request)
    sso_token = None
    if not user:
        user = sso_user(request)
        if user:
            sso_token = _new_session(request, user["id"], "sso")
    if not user:
        if path.startswith("/api/") or path == "/mcp":
            return JSONResponse({"detail": "Nicht angemeldet"}, 401, headers={"WWW-Authenticate": "Bearer"} if path == "/mcp" else None)
        return RedirectResponse("/login", 303)
    if path not in SELF_SERVICE:
        if user["role"] == "read" and request.method not in ("GET", "HEAD", "OPTIONS"):
            return JSONResponse({"detail": "Dieses Konto hat nur Leserechte"}, 403)
        if user["role"] != "admin" and path.startswith(ADMIN_ONLY):
            return JSONResponse({"detail": "Dafür sind Admin-Rechte nötig"}, 403)
    request.state.user = user
    audit.ACTOR.set(user["username"])
    resp = await call_next(request)
    return _set_cookie(request, resp, sso_token) if sso_token else resp


@router.get("/keys")
def list_keys():
    return db.q("SELECT id, name, prefix, role, created, created_by, last_used, expires FROM api_keys ORDER BY id")


@router.post("/keys")
def add_key(request: Request, data: dict = Body(...)):
    name, role = (data.get("name") or "").strip()[:60], data.get("role") or "read"
    if not name:
        raise HTTPException(400, "Der Schlüssel braucht einen Namen")
    if role not in KEY_ROLES:
        raise HTTPException(400, "Unbekanntes Recht")
    try:
        days = max(0, min(3650, int(data.get("days") or 0)))
    except (TypeError, ValueError):
        raise HTTPException(400, "Laufzeit in Tagen als Zahl angeben") from None
    token = KEY_PREFIX + secrets.token_urlsafe(32)
    kid = db.x("INSERT INTO api_keys(name,prefix,token_hash,role,created,created_by,expires) VALUES(?,?,?,?,?,?,?)",
               (name, token[:9], _th(token), role, db.now(), request.state.user["username"], db.now() + days * 86400 if days else None))
    audit.record("HomeAtlas", "API-Schlüssel anlegen", {"name": name, "recht": role, "tage": days or "unbegrenzt"})
    return {"id": kid, "token": token}          # der Schlüssel selbst wird nur dieses eine Mal gezeigt


@router.delete("/keys/{kid}")
def del_key(kid: int):
    k = db.one("SELECT name, role FROM api_keys WHERE id=?", (kid,))
    if not k:
        raise HTTPException(404, "Schlüssel nicht gefunden")
    db.x("DELETE FROM api_keys WHERE id=?", (kid,))
    audit.record("HomeAtlas", "API-Schlüssel löschen", {"name": k["name"], "recht": k["role"]})
    return {"ok": True}


@router.get("/vault")
def vault_status():
    rows = [r["config"] for t in db.SEALED for r in db.q(f"SELECT config FROM {t}")]
    return {"source": vault.source(), "locked": sum(vault.locked(c) for c in rows), "entries": len(rows)}


@router.post("/vault/reveal")
def vault_reveal(request: Request, data: dict = Body(...)):
    """Schlüssel zum Wegsichern anzeigen – nur nach erneuter Eingabe des eigenen Passworts."""
    u = db.one("SELECT pw FROM users WHERE id=?", (request.state.user["id"],))
    if not u or not check_pw(data.get("password") or "", u["pw"]):
        raise HTTPException(403, "Passwort stimmt nicht")
    if vault.source() == "env":
        raise HTTPException(400, "Der Schlüssel kommt aus der Umgebungsvariable HOMEATLAS_SECRET_KEY und wird hier nicht angezeigt")
    audit.record("HomeAtlas", "Schlüssel für Zugangsdaten angezeigt")
    return {"key": vault.current_key()}


@router.get("/status")
def status(request: Request):
    u = current_user(request)
    return {"setup": not has_users(), "user": u["username"] if u else None,
            "role": u["role"] if u else None, "min_len": MIN_LEN}


@router.post("/setup")
def setup(request: Request, data: dict = Body(...)):
    if has_users():
        raise HTTPException(403, "Die Einrichtung ist bereits abgeschlossen")
    name = _valid(data.get("username"), data.get("password"))
    uid = db.x("INSERT INTO users(username,pw,role,created) VALUES(?,?,'admin',?)", (name, hash_pw(data["password"]), db.now()))
    return _start_session(request, uid)


@router.post("/login")
def login(request: Request, data: dict = Body(...)):
    ip = request.client.host if request.client else "?"
    n, until = _fails.get(ip, [0, 0])
    if until > time.time():
        raise HTTPException(429, f"Zu viele Fehlversuche – bitte {int(until - time.time()) + 1} Sekunden warten")
    u = db.one("SELECT * FROM users WHERE username=?", ((data.get("username") or "").strip(),))
    ok = check_pw(data.get("password") or "", u["pw"] if u else _DUMMY) and bool(u)
    if not ok:
        n += 1
        _fails[ip] = [n, time.time() + min(900, 30 * 2 ** (n - 5)) if n >= 5 else 0]
        raise HTTPException(401, "Benutzername oder Passwort stimmt nicht")
    _fails.pop(ip, None)
    return _start_session(request, u["id"])


@router.post("/logout")
def logout(request: Request):
    tok = request.cookies.get(COOKIE) or request.cookies.get(OLD_COOKIE)
    out = {"ok": True}
    if tok:
        s = db.one("SELECT via FROM sessions WHERE token_hash=?", (_th(tok),))
        if s and s["via"] == "sso":
            out["redirect"] = SSO_LOGOUT          # sonst meldet das Portal beim nächsten Seitenaufruf gleich wieder an
        db.x("DELETE FROM sessions WHERE token_hash=?", (_th(tok),))
    resp = JSONResponse(out)
    resp.delete_cookie(COOKIE, path="/")
    resp.delete_cookie(OLD_COOKIE, path="/")
    return resp


@router.post("/password")
def password(request: Request, data: dict = Body(...)):
    me = db.one("SELECT * FROM users WHERE id=?", (request.state.user["id"],))
    if not check_pw(data.get("current") or "", me["pw"]):
        raise HTTPException(400, "Das aktuelle Passwort stimmt nicht")
    _valid(me["username"], data.get("new"))
    db.x("UPDATE users SET pw=? WHERE id=?", (hash_pw(data["new"]), me["id"]))
    # alle anderen Sitzungen dieses Kontos beenden
    db.x("DELETE FROM sessions WHERE user_id=? AND token_hash<>?", (me["id"], _th(request.cookies.get(COOKIE) or request.cookies.get(OLD_COOKIE, ""))))
    return {"ok": True}


@router.get("/users")
def users(request: Request):
    rows = db.q("SELECT id, username, role, sso, created, last_login FROM users ORDER BY id")
    return {"users": rows, "me": request.state.user["id"]}


def _role(data, default=None):
    role = data.get("role") or default
    if role not in ROLES:
        raise HTTPException(400, "Unbekanntes Recht")
    return role


def _last_admin(uid):
    u = db.one("SELECT role FROM users WHERE id=?", (uid,))
    return bool(u) and u["role"] == "admin" and db.one("SELECT count(*) c FROM users WHERE role='admin'")["c"] <= 1


@router.post("/users")
def add_user(data: dict = Body(...)):
    name = _valid(data.get("username"), data.get("password"))
    if db.one("SELECT id FROM users WHERE username=?", (name,)):
        raise HTTPException(400, "Diesen Benutzernamen gibt es schon")
    return {"id": db.x("INSERT INTO users(username,pw,role,created) VALUES(?,?,?,?)",
                       (name, hash_pw(data["password"]), _role(data, "read"), db.now()))}


@router.put("/users/{uid}")
def change_user(uid: int, request: Request, data: dict = Body(...)):
    u = db.one("SELECT * FROM users WHERE id=?", (uid,))
    if not u:
        raise HTTPException(404, "Benutzer nicht gefunden")
    if data.get("role") and data["role"] != u["role"]:
        if uid == request.state.user["id"]:
            raise HTTPException(400, "Das eigene Recht lässt sich nicht ändern")
        if _role(data) != "admin" and _last_admin(uid):
            raise HTTPException(400, "Es muss mindestens ein Admin-Konto bleiben")
        db.x("UPDATE users SET role=? WHERE id=?", (data["role"], uid))
    if data.get("password"):
        _valid(u["username"], data["password"])
        db.x("UPDATE users SET pw=? WHERE id=?", (hash_pw(data["password"]), uid))
        if uid != request.state.user["id"]:
            db.x("DELETE FROM sessions WHERE user_id=?", (uid,))
    return {"ok": True}


@router.delete("/users/{uid}")
def del_user(uid: int, request: Request):
    if uid == request.state.user["id"]:
        raise HTTPException(400, "Das eigene Konto lässt sich nicht löschen")
    if _last_admin(uid):
        raise HTTPException(400, "Es muss mindestens ein Admin-Konto bleiben")
    db.x("DELETE FROM sessions WHERE user_id=?", (uid,))
    db.x("DELETE FROM users WHERE id=?", (uid,))
    return {"ok": True}


def login_page(request: Request, render):
    if current_user(request):
        return RedirectResponse("/", 303)
    user = sso_user(request)
    if user:
        return _set_cookie(request, RedirectResponse("/", 303), _new_session(request, user["id"], "sso"))
    return render("login.html")
