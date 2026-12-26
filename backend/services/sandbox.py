"""Test orders for demo chats. Makes a new one, or reuses one of ours when the sandbox cannot make any."""
import logging
import random
import time
import uuid

from backend.services.tms import TMSClient, TMSError

log = logging.getLogger("sandbox")
OURS = "DLVS"                     # the sandbox gives this prefix to orders made through POST /v1/sandbox/ndr
CREATE_SECONDS, RETRY_AFTER = 12, 900


class TestOrders:
    def __init__(self, store, clock=time.monotonic):
        self.store, self.clock, self.down_until = store, clock, 0.0

    def get(self, tms: TMSClient, reason: str, language: str, name: str) -> tuple[str, bool]:
        """(awb, is it new). Raises TMSError if there is no order to use."""
        if self.clock() >= self.down_until:
            try:
                with tms.time_limit(CREATE_SECONDS):
                    return tms.create_test_ndr(reason, language, name, str(uuid.uuid4()))["awb"], True
            except TMSError as e:
                if "500" not in str(e):           # only busy, not broken
                    raise
                self.down_until = self.clock() + RETRY_AFTER
                log.warning("cannot make a test order, reusing an older one: %s", e)
        return self._reuse(tms), False

    def _reuse(self, tms: TMSClient) -> str:
        ours = [n["awb"] for n in tms.newest_ndrs() if n["awb"].startswith(OURS)]
        random.shuffle(ours)
        last_used = {r["awb"]: r["at"] for r in self.store.query("SELECT awb, MAX(created_at) AS at FROM conversations GROUP BY awb")}
        for awb in sorted(ours, key=lambda a: last_used.get(a, "")):       # least recently used first
            ship = tms.get_shipment(awb)
            if not ship["opted_out"] and "RTO" not in ship["status"]:
                return awb
        raise TMSError("no test order can be used")
