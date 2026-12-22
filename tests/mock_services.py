"""Attrappen: Pi-hole v6 (Port 8781), Caddy-Admin (8782). Start: python3 svc.py"""
import json, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
STATE = {"hosts": ["192.168.178.40 immich.home.lan", "192.168.178.40 n8n.home.lan", "192.168.178.40 alt.home.lan",
                   "192.168.178.30 nas.home.lan nas", "192.168.178.99 geist.home.lan"],
         "cnames": ["fotos.home.lan,immich.home.lan"], "sessions": set(), "sudo": True, "log": []}
CADDY = {"apps": {"http": {"servers": {"srv0": {"listen": [":443"], "routes": [
    {"match": [{"host": ["immich.home.lan"]}], "handle": [{"handler": "subroute", "routes": [{"handle": [{"handler": "reverse_proxy", "upstreams": [{"dial": "192.168.178.40:2283"}]}]}]}], "terminal": True},
    {"match": [{"host": ["n8n.home.lan", "auto.example.de"]}], "handle": [{"handler": "subroute", "routes": [{"handle": [{"handler": "reverse_proxy", "upstreams": [{"dial": "localhost:5678"}]}]}]}]},
    {"match": [{"host": ["paperless.home.lan"]}], "handle": [{"handler": "reverse_proxy", "upstreams": [{"dial": "192.168.178.20:8000"}]}]},
    {"handle": [{"handler": "static_response"}]}]}}}}}
class Pi(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, obj=None):
        b = json.dumps(obj).encode() if obj is not None else b""
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def _body(self):
        n = int(self.headers.get("Content-Length") or 0); return json.loads(self.rfile.read(n) or b"{}") if n else {}
    def _auth(self):
        return self.headers.get("X-FTL-SID") in STATE["sessions"]
    def do_POST(self):
        if self.path == "/api/auth":
            if self._body().get("password") != "app-passwort": return self._send(401, {"error": {"key": "unauthorized"}})
            sid = f"sid{len(STATE['log'])}{len(STATE['sessions'])}"; STATE["sessions"].add(sid); STATE["log"].append("login")
            return self._send(200, {"session": {"valid": True, "sid": sid, "csrf": "x", "validity": 300}})
        self._send(404, {})
    def do_GET(self):
        if not self._auth(): return self._send(401, {"error": {"key": "unauthorized"}})
        if self.path == "/api/config/dns/hosts": return self._send(200, {"config": {"dns": {"hosts": STATE["hosts"]}}})
        if self.path == "/api/config/dns/cnameRecords": return self._send(200, {"config": {"dns": {"cnameRecords": STATE["cnames"]}}})
        self._send(404, {})
    def do_PUT(self):
        from urllib.parse import unquote
        if not self._auth(): return self._send(401, {})
        if not STATE["sudo"]: return self._send(403, {"error": {"key": "forbidden", "message": "app_sudo"}})
        for pre, key in (("/api/config/dns/hosts/", "hosts"), ("/api/config/dns/cnameRecords/", "cnames")):
            if self.path.startswith(pre):
                v = unquote(self.path[len(pre):])
                if v in STATE[key]: return self._send(400, {"error": {"key": "bad_request", "message": "Item already present"}})
                STATE[key].append(v); STATE["log"].append("put " + v); return self._send(201, {})
        self._send(404, {})
    def do_DELETE(self):
        from urllib.parse import unquote
        if self.path == "/api/auth":
            STATE["sessions"].discard(self.headers.get("X-FTL-SID")); STATE["log"].append("logout"); return self._send(204)
        if not self._auth(): return self._send(401, {})
        for pre, key in (("/api/config/dns/hosts/", "hosts"), ("/api/config/dns/cnameRecords/", "cnames")):
            if self.path.startswith(pre):
                v = unquote(self.path[len(pre):])
                if v not in STATE[key]: return self._send(404, {})
                STATE[key].remove(v); STATE["log"].append("del " + v); return self._send(204)
        self._send(404, {})
class Caddy(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        b = json.dumps(CADDY).encode() if self.path == "/config/" else b"{}"
        self.send_response(200 if self.path == "/config/" else 404); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
def start(pi=8781, caddy=8782):
    out = []
    for port, h in ((pi, Pi), (caddy, Caddy)):
        s = ThreadingHTTPServer(("127.0.0.1", port), h); threading.Thread(target=s.serve_forever, daemon=True).start(); out.append(s)
    return out
if __name__ == "__main__":
    start(); threading.Event().wait()
