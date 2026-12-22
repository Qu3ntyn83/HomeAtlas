#!/usr/bin/env python3
"""Brücke für MCP-Clients, die nur lokale Programme starten (stdio), zum MCP-Server von HomeAtlas.

Liest JSON-RPC-Zeilen von der Standardeingabe, schickt sie an http://<homeatlas>/mcp und gibt die Antworten aus.
Braucht nur Python 3 (keine Pakete). Adresse und Schlüssel kommen aus der Umgebung:
    HOMEATLAS_URL    z. B. http://192.168.178.40:8099
    HOMEATLAS_TOKEN  API-Schlüssel aus System → API-Schlüssel (Recht „Lesen“, für schreibende Werkzeuge „Ändern“)
"""
import json
import os
import sys
import urllib.error
import urllib.request

URL = os.environ.get("HOMEATLAS_URL", "").rstrip("/") + "/mcp"
TOKEN = os.environ.get("HOMEATLAS_TOKEN", "")
# direkt verbinden: HomeAtlas steht im eigenen Netz, ein Proxy aus der Umgebung führt dort nicht hin
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def forward(line):
    req = urllib.request.Request(URL, data=line.encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Accept": "application/json", "Authorization": "Bearer " + TOKEN})
    with OPENER.open(req, timeout=60) as r:
        return r.read().decode()


def main():
    if not TOKEN or URL == "/mcp":
        sys.stderr.write("HOMEATLAS_URL und HOMEATLAS_TOKEN müssen gesetzt sein\n")
        return 2
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        try:
            out = forward(line)
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:300]
            out = json.dumps({"jsonrpc": "2.0", "id": msg.get("id"), "error": {"code": -32000, "message": f"HomeAtlas antwortet mit {e.code}: {detail}"}}) if "id" in msg else ""
        except Exception as e:  # noqa: BLE001
            out = json.dumps({"jsonrpc": "2.0", "id": msg.get("id"), "error": {"code": -32000, "message": f"HomeAtlas nicht erreichbar: {e}"}}) if "id" in msg else ""
        if out.strip():
            sys.stdout.write(out.strip() + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
