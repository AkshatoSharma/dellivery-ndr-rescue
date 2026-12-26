"""Passwords, sessions and simple rate limits."""
import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return salt.hex() + ":" + hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def check_password(password: str, stored: str) -> bool:
    salt, _, digest = stored.partition(":")
    found = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()
    return hmac.compare_digest(found, digest)


class Auth:
    def __init__(self, store, settings):
        self.store = store
        for name, password, role in (("desk", settings.desk_password, "desk"), ("admin", settings.admin_password, "admin")):
            store.query("INSERT OR REPLACE INTO users VALUES (?,?,?)", name, hash_password(password), role)
        self._nobody = hash_password(secrets.token_hex(8))

    def login(self, username: str, password: str) -> bool:
        user = self.store.one("SELECT password FROM users WHERE username=?", username)
        return check_password(password, user["password"] if user else self._nobody) and user is not None

    def open_session(self, subject: str, hours: int = 12) -> str:
        token = secrets.token_urlsafe(32)
        expires = datetime.now(timezone.utc) + timedelta(hours=hours)
        self.store.query("INSERT INTO sessions VALUES (?,?,?)", self._hash(token), subject,
                         expires.isoformat(timespec="milliseconds"))
        return token

    def subject(self, token: str | None) -> str | None:
        row = token and self.store.one("SELECT subject FROM sessions WHERE token_hash=? AND expires_at > ?", self._hash(token),
                                       datetime.now(timezone.utc).isoformat(timespec="milliseconds"))
        return row["subject"] if row else None

    def user(self, token: str | None) -> dict | None:
        subject = self.subject(token)
        if not subject or not subject.startswith("user:"):
            return None
        return self.store.one("SELECT username, role FROM users WHERE username=?", subject[5:])

    def close_session(self, token: str | None) -> None:
        if token:
            self.store.query("DELETE FROM sessions WHERE token_hash=?", self._hash(token))

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()


class Throttle:
    """At most `limit` hits per key in `seconds`."""

    def __init__(self, limit: int, seconds: float, clock=time.monotonic):
        self.limit, self.seconds, self.clock = limit, seconds, clock
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def _recent(self, key: str) -> deque:
        hits = self._hits[key]
        while hits and self.clock() - hits[0] >= self.seconds:
            hits.popleft()
        return hits

    def is_full(self, key: str) -> bool:
        with self._lock:
            return len(self._recent(key)) >= self.limit

    def allow(self, key: str) -> bool:
        with self._lock:
            hits = self._recent(key)
            if len(hits) >= self.limit:
                return False
            hits.append(self.clock())
            return True
