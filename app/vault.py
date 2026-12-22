"""Zugangsdaten verschlüsselt ablegen (Fernet: AES-128-CBC mit HMAC).

Der Schlüssel liegt nicht in der Datenbank und damit nicht in Sicherungen:
  1. Umgebungsvariable HOMEATLAS_SECRET_KEY (Fernet-Schlüssel oder beliebige Passphrase), sonst
  2. Datei data/secret.key – wird beim ersten Start erzeugt (nur für den Besitzer lesbar).

Wer eine Sicherung auf einem neuen Host einspielt, braucht den Schlüssel dazu. Fehlt er,
bleiben die Zugangsdaten unlesbar und müssen in den Anbindungen neu eingetragen werden.
"""
import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken

PREFIX = "enc1:"
SECRET_KEYS = set()          # Feldnamen, die verschlüsselt werden; die Module tragen ihre Felder beim Import ein
_cache = {}


def keyfile():
    from . import db
    return db.DATA / "secret.key"


def source():
    return "env" if (os.environ.get("HOMEATLAS_SECRET_KEY") or "").strip() else "file"


def _key():
    raw = (os.environ.get("HOMEATLAS_SECRET_KEY") or "").strip()
    if raw:
        try:
            Fernet(raw.encode())
            return raw.encode()
        except (ValueError, TypeError):          # Passphrase: daraus einen Schlüssel ableiten
            return base64.urlsafe_b64encode(hashlib.scrypt(raw.encode(), salt=b"homeatlas-vault-v1", n=2 ** 14, r=8, p=1, dklen=32))
    path = keyfile()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(Fernet.generate_key())
    return path.read_bytes().strip()


def _fernet():
    k = _key()
    if k not in _cache:
        _cache.clear()
        _cache[k] = Fernet(k)
    return _cache[k]


def current_key():
    return _key().decode()


def seal(value):
    """Klartext → 'enc1:…'. Leere und schon verschlüsselte Werte bleiben, wie sie sind."""
    if not isinstance(value, str) or not value or value.startswith(PREFIX):
        return value
    return PREFIX + _fernet().encrypt(value.encode()).decode()


def unseal(value):
    """'enc1:…' → Klartext. Passt der Schlüssel nicht, bleibt der verschlüsselte Wert stehen (nichts geht verloren)."""
    if not isinstance(value, str) or not value.startswith(PREFIX):
        return value
    try:
        return _fernet().decrypt(value[len(PREFIX):].encode()).decode()
    except (InvalidToken, ValueError):
        return value


def seal_cfg(cfg):
    return {k: (seal(v) if k in SECRET_KEYS else v) for k, v in cfg.items()} if isinstance(cfg, dict) else cfg


def unseal_cfg(cfg):
    return {k: unseal(v) for k, v in cfg.items()} if isinstance(cfg, dict) else cfg


def locked(cfg):
    """True, wenn ein Wert nicht entschlüsselt werden konnte."""
    return isinstance(cfg, dict) and any(isinstance(v, str) and v.startswith(PREFIX) for v in cfg.values())


LOCKED_MSG = ("Zugangsdaten nicht lesbar: der Schlüssel passt nicht zu dieser Datenbank. "
              "Schlüssel zurückspielen (data/secret.key oder HOMEATLAS_SECRET_KEY) oder die Zugangsdaten neu eintragen.")
