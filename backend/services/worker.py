"""Background jobs: find new failed deliveries, contact, remind and retry."""
import logging
import threading
import time
from datetime import datetime, timedelta, timezone

from backend.services.planning import IST

log = logging.getLogger("worker")
SWEEP_PAUSE = 4.0          # seconds between pages, so a full sweep leaves room for live chats


def quiet_hours(now: datetime) -> bool:
    return not 9 <= now.astimezone(IST).hour < 21


class Worker:
    def __init__(self, settings, store, agent):
        self.settings, self.store, self.agent = settings, store, agent
        self.jobs = [("retry", 30, self.retry_writes), ("remind", 30, self.remind), ("cleanup", 3600, self.cleanup)]
        if settings.tms_api_key:
            self.jobs += [("poll", 60, self.poll), ("contact", 30, self.contact)]
        self._due = {name: 0.0 for name, _, _ in self.jobs}
        self._stop = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._loop, daemon=True, name="worker").start()
        if self.settings.tms_api_key:
            threading.Thread(target=self._sweep_loop, daemon=True, name="sweep").start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(5):
            self.tick(time.monotonic())

    def tick(self, clock: float) -> None:
        for name, every, job in self.jobs:
            if clock >= self._due[name]:
                self._due[name] = clock + every
                self._safely(name, job)

    def _sweep_loop(self) -> None:
        while True:
            self._safely("sweep", self.sweep)
            if self._stop.wait(1800):
                return

    @staticmethod
    def _safely(name: str, job) -> None:
        try:
            job()
        except Exception as e:                       # one broken job must not stop the others
            log.warning("job %s failed: %s", name, type(e).__name__)

    def poll(self) -> None:
        self._import(self.agent.tms_for(self.settings.tms_api_key).newest_ndrs())

    def sweep(self) -> None:
        for i, ndr in enumerate(self.agent.tms_for(self.settings.tms_api_key).iter_ndrs()):
            if i and i % 50 == 0 and self._stop.wait(SWEEP_PAUSE):
                return
            self._import([ndr])

    def _import(self, ndrs: list[dict]) -> None:
        for ndr in ndrs:
            if self.store.add_shipment(ndr, "live"):
                self.store.add_event(ndr["awb"], None, "delivery_failed", reason=ndr["reason_code"],
                                     attempt=ndr["attempt_no"], at=ndr["attempted_at"])

    def contact(self) -> None:
        if not self.settings.auto_contact or quiet_hours(self.agent.now()):
            return
        oldest = self._ago(self.settings.auto_contact_max_age_minutes)
        for row in self.store.query("SELECT awb FROM shipments WHERE status='new' AND source='live' "
                                    "AND attempted_at >= ? ORDER BY attempted_at LIMIT 5", oldest):
            self.agent.start(self.settings.tms_api_key, row["awb"])

    def remind(self) -> None:
        waits = [("demo", self.settings.demo_reminder_minutes)]
        if not quiet_hours(self.agent.now()):
            waits.append(("live", self.settings.reminder_minutes))
        for source, minutes in waits:
            for row in self.store.query(
                    "SELECT id FROM conversations WHERE (status='open' OR (status='resolved' AND booked_at IS NULL)) AND source=? AND last_out_at < ? "
                    "AND (last_in_at IS NULL OR last_in_at <= last_out_at)", source, self._ago(minutes)):
                self.agent.remind(row["id"])

    def retry_writes(self) -> None:
        for cid in self.store.pending_writes():
            self.agent.resume(cid)

    def cleanup(self) -> None:
        self.store.query("DELETE FROM sessions WHERE expires_at < ?", self._ago(0))
        self.store.query("UPDATE conversations SET tms_key='' WHERE source='eval' AND created_at < ?", self._ago(7 * 1440))

    def _ago(self, minutes: int) -> str:
        then = self.agent.now().astimezone(timezone.utc) - timedelta(minutes=minutes)
        return then.isoformat(timespec="milliseconds")
