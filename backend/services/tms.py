"""TMS client: rate limited, retried with backoff, and safe to retry without double booking."""
from __future__ import annotations

import hashlib
import json
import logging
import random
import re
import threading
import time
from collections import deque
from contextlib import contextmanager
from typing import Callable, Iterator

import httpx

log = logging.getLogger("tms")
logging.getLogger("httpx").setLevel(logging.WARNING)  # it logs full URLs at INFO

DEFAULT_BASE_URL = "https://em6eedf3kv.ap-south-1.awsapprunner.com"
RATE_LIMIT = 28          # the TMS allows 30; keep 2 spare
WINDOW_SECONDS = 60.0
MAX_ATTEMPTS = 6
PER_PAGE = 50


class TMSError(Exception):
    """Base class for every TMS failure."""


class TMSRejected(TMSError):
    """The TMS said no (4xx), e.g. SUNDAY or BAD_SLOT. Retrying cannot help."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code, self.message = status, code, message


class TMSUnavailable(TMSError):
    """Retries ran out. For a write: call again later with the SAME decision_id."""


class TMSMismatch(TMSError):
    """The TMS answered 200, but its state is not what we asked for."""


class RateLimiter:
    """Sliding window: at most `limit` requests in any `window` seconds."""

    def __init__(self, limit=RATE_LIMIT, window=WINDOW_SECONDS,
                 clock=time.monotonic, sleep=time.sleep):
        self.limit, self.window = limit, window
        self.clock, self.sleep = clock, sleep
        self._sent: deque[float] = deque()
        self._lock = threading.Lock()

    def acquire(self, deadline: float = float("inf")) -> None:
        while True:
            with self._lock:
                now = self.clock()
                while self._sent and now - self._sent[0] >= self.window:
                    self._sent.popleft()
                if len(self._sent) < self.limit:
                    self._sent.append(now)
                    return
                wait = self.window - (now - self._sent[0])
            if self.clock() + wait > deadline:
                raise TMSUnavailable("rate limit reached and no time left")
            self.sleep(wait + 0.01)


_limiters: dict[str, RateLimiter] = {}
_limiters_lock = threading.Lock()


def limiter_for(api_key: str) -> RateLimiter:
    """The limit is per key, so every client using the same key shares one limiter."""
    with _limiters_lock:
        return _limiters.setdefault(api_key, RateLimiter())


def idempotency_key(awb: str, action: str, decision_id: str, body: dict) -> str:
    """Same decision, same key. Without decision_id, slot A -> B -> A would replay A's old reply."""
    raw = json.dumps([awb, action, decision_id, body], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


class TMSClient:
    def __init__(self, api_key: str, base_url: str = DEFAULT_BASE_URL,
                 transport: httpx.BaseTransport | None = None,
                 limiter: RateLimiter | None = None,
                 sleep: Callable[[float], None] = time.sleep):
        self._http = httpx.Client(base_url=base_url, transport=transport, timeout=8.0,
                                  headers={"Authorization": f"Bearer {api_key}"})
        self._limiter = limiter or limiter_for(api_key)
        self._sleep = sleep
        self._local = threading.local()
        self.recent: deque[bool] = deque(maxlen=20)

    @contextmanager
    def time_limit(self, seconds: float):
        """Give up on retries after this many seconds, for the current thread only. A shorter outer limit wins."""
        outer = getattr(self._local, "deadline", float("inf"))
        self._local.deadline = min(outer, self._limiter.clock() + seconds)
        try:
            yield
        finally:
            self._local.deadline = outer

    @property
    def is_slow(self) -> bool:
        return len(self.recent) >= 5 and self.recent.count(False) / len(self.recent) > 0.3

    # ---------------------------------------------------------------- transport

    def _request(self, method: str, path: str, *, params: dict | None = None,
                 body: dict | None = None, idem: str | None = None) -> dict:
        if method != "GET" and not idem:
            raise ValueError("Every write needs an idempotency key")
        headers = {"Idempotency-Key": idem} if idem else {}
        deadline = getattr(self._local, "deadline", float("inf"))
        shown = re.sub(r"/pincodes/.*", "/pincodes/*", path)      # a pincode is part of an address
        problem, delay = "", 0.0
        for attempt in range(MAX_ATTEMPTS):
            if attempt:
                if self._limiter.clock() + delay > deadline:
                    break
                self._sleep(delay)
            delay = min(0.5 * 2 ** attempt, 8.0) * random.uniform(0.5, 1.0)
            self._limiter.acquire(deadline)
            try:
                r = self._http.request(method, path, params=params, json=body, headers=headers)
            except httpx.TransportError as e:
                problem = type(e).__name__
            else:
                if r.status_code == 429:
                    problem = "429"
                    delay = _retry_after(r, default=delay)
                elif r.status_code >= 500:
                    problem = str(r.status_code)
                elif r.status_code >= 400:
                    raise _rejection(r)
                else:
                    try:
                        out = r.json()
                        self.recent.append(True)
                        return out
                    except ValueError:
                        problem = "unreadable body"
            self.recent.append(False)
            log.warning("tms %s %s failed: %s (try %d)", method, shown, problem, attempt + 1)
        raise TMSUnavailable(f"{method} {shown}: {problem} after {attempt + 1} tries")

    # -------------------------------------------------------------------- reads

    def ndr_page(self, page: int = 1, status: str = "open") -> dict:
        return self._request("GET", "/v1/ndr",
                             params={"status": status, "page": page, "per_page": PER_PAGE})

    def iter_ndrs(self, status: str = "open") -> Iterator[dict]:
        """Every NDR once. Rows shift while we page, so a missed one is caught by the next sweep."""
        page, seen = 1, set()
        while page:
            out = self.ndr_page(page, status)
            for ndr in out["data"]:
                if ndr["ndr_id"] not in seen:
                    seen.add(ndr["ndr_id"])
                    yield ndr
            page = out["next_page"]

    def newest_ndrs(self) -> list[dict]:
        """New NDRs are added at the END, so read the last two pages, not all 40."""
        first = self.ndr_page(1)
        last = max(1, -(-first["total"] // PER_PAGE))     # ceiling division
        rows = list(first["data"]) if last <= 2 else []
        for page in range(max(2, last - 1), last + 1):
            rows += self.ndr_page(page)["data"]
        return rows

    def get_ndr(self, awb: str) -> dict | None:
        rows = self._request("GET", "/v1/ndr", params={"awb": awb})["data"]
        return rows[-1] if rows else None

    def get_shipment(self, awb: str) -> dict:
        """Current truth. The NDR row keeps the OLD address after an address update."""
        return self._request("GET", f"/v1/shipments/{awb}")

    def is_serviceable(self, pincode: str) -> bool:
        """A bad pincode still comes back as HTTP 200, so read the flags."""
        if not re.fullmatch(r"[1-9][0-9]{5}", pincode):
            return False                                  # saves a request
        out = self._request("GET", f"/v1/pincodes/{pincode}")
        return bool(out["valid"] and out["serviceable"])

    # ------------------------------------------------------------------- writes

    def _write(self, awb: str, action: str, body: dict, decision_id: str,
               done: Callable[[dict], bool]) -> dict:
        """Apply one decision. `done(shipment)` says whether the state is what we want."""
        before = self.get_shipment(awb)
        if done(before):
            return before          # already true: writing again would double-book
        key = idempotency_key(awb, action, decision_id, body)
        try:
            after = self._request("POST", f"/v1/shipments/{awb}/{action}", body=body, idem=key)
        except TMSUnavailable:
            after = self.get_shipment(awb)   # every reply was lost: did it land anyway?
            if done(after):
                return after
            raise
        if not done(after):
            raise TMSMismatch(f"{action} on {awb}: accepted, but the state is different")
        return after

    def create_test_ndr(self, reason: str, language: str, name: str, request_id: str) -> dict:
        return self._request("POST", "/v1/sandbox/ndr", idem=request_id,
                             body={"reason_code": reason, "language": language, "customer_name": name})

    def reattempt(self, awb: str, date: str, slot: str, decision_id: str, note: str = "") -> dict:
        want = {"date": date, "slot": slot}
        return self._write(awb, "reattempt", {**want, "note": note}, decision_id,
                           lambda s: s["next_attempt"] == want)

    def update_address(self, awb: str, line1: str, landmark: str, city: str,
                       pincode: str, decision_id: str) -> dict:
        """Does NOT schedule a delivery; that needs a separate reattempt()."""
        want = {"line1": line1, "landmark": landmark, "city": city, "pincode": pincode}

        def done(s: dict) -> bool:
            got = s["address"]
            # The TMS returns an empty landmark as null or leaves it out: "" means the same.
            same_landmark = (got.get("landmark") or "") == (landmark or "")
            return same_landmark and all(got.get(k) == want[k] for k in ("line1", "city", "pincode"))

        return self._write(awb, "address", want, decision_id, done)

    def switch_to_prepaid(self, awb: str, decision_id: str) -> dict:
        """The result has payment_link. Does NOT schedule a delivery."""
        return self._write(awb, "payment-mode", {"mode": "prepaid"}, decision_id,
                           lambda s: s["payment_mode"].startswith("PREPAID"))

    def mark_rto(self, awb: str, reason: str, decision_id: str) -> dict:
        return self._write(awb, "rto", {"reason": reason}, decision_id,
                           lambda s: "RTO" in s["status"])

    def opt_out(self, awb: str, decision_id: str) -> dict:
        return self._write(awb, "opt-out", {}, decision_id, lambda s: s["opted_out"] is True)


def _retry_after(r: httpx.Response, default: float) -> float:
    try:
        return max(0.0, float(r.headers["Retry-After"]))
    except (KeyError, ValueError):
        return default


def _rejection(r: httpx.Response) -> TMSRejected:
    try:
        err = r.json()["error"]
        return TMSRejected(r.status_code, err["code"], err["message"])
    except (ValueError, KeyError, TypeError):
        return TMSRejected(r.status_code, "UNKNOWN", "unexpected error body")
