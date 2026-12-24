import logging
import random

import httpx
import pytest

from backend.services.tms import (RateLimiter, TMSClient, TMSMismatch, TMSRejected,
                            TMSUnavailable, idempotency_key)
from tests.fake_tms import Clock, FakeTMS


def make(ndrs=1):
    clock = Clock()
    fake = FakeTMS(clock, ndrs)
    client = TMSClient("SECRET-KEY", transport=httpx.MockTransport(fake.handler),
                       limiter=RateLimiter(clock=clock, sleep=clock.sleep), sleep=clock.sleep)
    return client, fake, clock


def posts(fake):
    return [r for _, r in fake.requests if r.method == "POST"]


def test_retries_500_then_succeeds():
    client, fake, _ = make()
    fake.faults = ["500", "500"]
    assert client.get_shipment("AWB0")["awb"] == "AWB0"
    assert len(fake.requests) == 3


def test_429_waits_for_retry_after():
    client, fake, clock = make()
    fake.faults = ["429"]
    client.get_shipment("AWB0")
    assert clock.now >= 7


def test_4xx_is_not_retried():
    client, fake, _ = make()
    with pytest.raises(TMSRejected) as e:
        client.reattempt("AWB0", "2026-12-27", "morning", "d1")
    assert e.value.code == "SUNDAY"
    assert len(posts(fake)) == 1


def test_pagination_reads_everything_within_the_rate_limit():
    client, fake, clock = make(ndrs=2002)
    rows = list(client.iter_ndrs())
    assert len({r["ndr_id"] for r in rows}) == 2002
    assert len(fake.requests) == 41          # no 429, so no extra requests
    assert clock.now > 60                    # 41 requests cannot fit in one minute


def test_newest_ndrs_come_from_the_last_pages():
    client, fake, _ = make(ndrs=2002)
    assert "NDR2001" in {r["ndr_id"] for r in client.newest_ndrs()}
    assert len(fake.requests) == 3


@pytest.mark.parametrize("ndrs", [0, 1, 50, 51, 100, 101])
def test_newest_ndrs_page_edges(ndrs):
    client, _, _ = make(ndrs=ndrs)
    ids = [r["ndr_id"] for r in client.newest_ndrs()]
    assert len(ids) == len(set(ids))
    if ndrs:
        assert f"NDR{ndrs - 1}" in ids


@pytest.mark.parametrize("fault", ["lost", "lost500"])
def test_lost_response_books_once_with_one_key(fault):
    client, fake, _ = make()
    fake.faults = [None, fault, fault]       # None: the read before the write
    client.reattempt("AWB0", "2026-12-25", "evening", "d1")
    assert len(posts(fake)) == 3
    assert len({r.headers["Idempotency-Key"] for r in posts(fake)}) == 1
    assert fake.events("AWB0", "reattempt") == ["reattempt"]


def test_every_reply_lost_is_settled_by_reading_the_shipment():
    client, fake, _ = make()
    fake.faults = [None] + ["lost"] * 6
    out = client.reattempt("AWB0", "2026-12-25", "evening", "d1")
    assert out["next_attempt"] == {"date": "2026-12-25", "slot": "evening"}


def test_same_slot_again_writes_nothing():
    client, fake, _ = make()
    client.reattempt("AWB0", "2026-12-25", "evening", "d1")
    client.reattempt("AWB0", "2026-12-25", "evening", "d2")
    assert len(posts(fake)) == 1


def test_customer_changes_mind_and_changes_back():
    client, fake, _ = make()
    for n, day in enumerate(["2026-12-25", "2026-12-26", "2026-12-25"]):
        client.reattempt("AWB0", day, "morning", f"d{n}")
    assert fake.ships["AWB0"]["next_attempt"]["date"] == "2026-12-25"


def test_silent_replay_is_detected():
    client, fake, _ = make()
    body = {"date": "2026-12-26", "slot": "evening", "note": ""}
    # Pretend this key was already used for a different slot.
    fake.replays[idempotency_key("AWB0", "reattempt", "d1", body)] = {
        "next_attempt": {"date": "2026-12-25", "slot": "morning"}}
    with pytest.raises(TMSMismatch):
        client.reattempt("AWB0", "2026-12-26", "evening", "d1")


def test_address_prepaid_rto_opt_out():
    client, fake, _ = make(ndrs=4)
    a = client.update_address("AWB0", "Flat 302", "SBI ATM", "Mumbai", "400021", "d1")
    assert a["address"]["pincode"] == "400021" and a["next_attempt"] is None
    assert client.switch_to_prepaid("AWB1", "d1")["payment_link"]
    assert client.mark_rto("AWB2", "not ordered", "d1")["status"] == "RTO_CONFIRMED"
    assert client.opt_out("AWB3", "d1")["opted_out"] is True


def test_address_without_a_landmark():
    """The TMS stores an empty landmark as null; that still counts as the address we sent."""
    client, fake, _ = make()
    a = client.update_address("AWB0", "12 Test Road", "", "Mumbai", "400021", "d1")
    assert a["address"] == {"line1": "12 Test Road", "landmark": None, "city": "Mumbai", "pincode": "400021"}
    client.update_address("AWB0", "12 Test Road", "", "Mumbai", "400021", "d2")
    assert fake.events("AWB0", "address") == ["address"]     # already true: not written again


def test_pincode_check():
    client, fake, _ = make()
    assert client.is_serviceable("400021")
    assert not client.is_serviceable("999999")
    before = len(fake.requests)
    assert not client.is_serviceable("40002")
    assert len(fake.requests) == before      # short pincode never reaches the TMS


def test_logs_have_no_key_and_no_address(caplog):
    client, fake, _ = make()
    fake.faults = [None, "500"]
    with caplog.at_level(logging.DEBUG):
        client.update_address("AWB0", "Flat 302 Shanti", "SBI ATM", "Mumbai", "400021", "d1")
    assert "failed: 500" in caplog.text
    assert "SECRET-KEY" not in caplog.text and "Shanti" not in caplog.text


def test_torture_no_double_bookings():
    """3,000 bookings while 60% of requests fail in some way."""
    rng = random.Random(7)
    random.seed(7)
    gave_up = 0
    for _ in range(3000):
        client, fake, _ = make()
        fake.pick_fault = lambda: rng.choice(["500", "lost", "lost500", None, None])
        for _ in range(20):                  # what a job queue would do: try again later
            try:
                client.reattempt("AWB0", "2026-12-25", "evening", "d1")
                break
            except TMSUnavailable:
                gave_up += 1
        else:
            pytest.fail("never succeeded")
        assert fake.events("AWB0", "reattempt") == ["reattempt"]
    assert gave_up > 0                       # proves the give-up path was exercised
