"""One administrator, a single-use setup code and revocable browser sessions."""
import hashlib
import json
import secrets
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from fastapi import HTTPException

COOKIE = "ct_session"
TTL = 12 * 3600


def private_write(path, text):
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
        tmp.write(text)
    Path(tmp.name).replace(path)


def derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=32768, r=8,
                          p=3, maxmem=64 * 1024**2).hex()


class Admin:
    def __init__(self, data):
        data.mkdir(parents=True, exist_ok=True)
        self.file = data / "admin.json"
        self.code = data / "setup-code"
        self.lock = Lock()
        self.sessions = {}
        self.failures = []
        if not self.file.exists() and not self.code.exists():
            private_write(self.code, secrets.token_urlsafe(24))

    def valid(self, token):
        return self.sessions.get(token, 0) > time.monotonic()

    def login(self, body):
        with self.lock:
            now = time.monotonic()
            self.failures = [t for t in self.failures if now-t < 60]
            if len(self.failures) >= 6:
                raise HTTPException(429, "Réessaie dans une minute.")
            self.failures.append(now)
            password = body.get("password")
            if not isinstance(password, str) or not 12 <= len(password) <= 256:
                raise HTTPException(422, "12 à 256 caractères requis.")
            if not self.file.exists():
                supplied = body.get("code")
                if not isinstance(supplied, str) or not secrets.compare_digest(
                        supplied.strip().encode(), self.code.read_bytes()):
                    raise HTTPException(401, "Code incorrect.")
                salt = secrets.token_hex(16)
                private_write(self.file, json.dumps(dict(salt=salt, key=derive(password, salt))))
                self.code.unlink(missing_ok=True)
            else:
                saved = json.loads(self.file.read_text())
                if not secrets.compare_digest(derive(password, saved["salt"]), saved["key"]):
                    raise HTTPException(401, "Mot de passe incorrect.")
            self.failures.clear()
            self.sessions = {k: v for k,v in self.sessions.items() if v > now}
            token = secrets.token_urlsafe(32)
            self.sessions[token] = now + TTL
            return token
