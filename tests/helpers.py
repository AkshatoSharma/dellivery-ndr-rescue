"""A conversation against the fake TMS, with fake time."""
from datetime import datetime

import httpx

from backend.db.store import Store
from backend.services.agent import Agent
from backend.services.planning import IST
from backend.services.tms import RateLimiter, TMSClient
from tests.fake_tms import Clock, FakeTMS

THU_10AM = datetime(2026, 12, 24, 10, 0, tzinfo=IST)


def fake_client(fake: FakeTMS, clock: Clock) -> TMSClient:
    return TMSClient("SECRET-KEY", transport=httpx.MockTransport(fake.handler),
                     limiter=RateLimiter(clock=clock, sleep=clock.sleep), sleep=clock.sleep)


class Chat:
    def __init__(self, reason="CUSTOMER_NOT_REACHABLE", lang="en", now=THU_10AM, reader=None, **options):
        self.now, self.clock = now, Clock()
        self.fake = FakeTMS(self.clock, ndrs=0)
        self.fake.today = now.date()
        self.fake.add("A1", reason, lang)
        self.tms = fake_client(self.fake, self.clock)
        self.store = Store()
        self.agent = Agent(self.store, lambda key: self.tms, reader, now=lambda: self.now, **options)
        self.cid, self.opening = self.agent.start("k", "A1")

    @property
    def state(self):
        return self.store.conversation(self.cid)["state"]

    @property
    def ship(self):
        return self.fake.ships["A1"]

    def say(self, *turns):
        out = []
        for t in turns:
            out = self.agent.reply(self.cid, t)
        return " ".join(out)
