"""Findings from the last QA round."""
import logging
from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.services.language.parser import understand
from tests.helpers import Chat
from tests.test_web import ORIGIN, Site

THURSDAY = date(2026, 12, 24)


def test_a_stranger_cannot_lock_the_desk_out():
    site = Site()
    for i in range(30):
        TestClient(site.app, headers=ORIGIN, client=(f"10.0.0.{i}", 1)).post("/login", data={"username": "desk", "password": "wrong"})
    page = TestClient(site.app, headers=ORIGIN).post("/login", data={"username": "desk", "password": "demo-desk-2026"})
    assert page.url.path == "/inbox"


@pytest.mark.parametrize("text", ["I'll beat up the courier if he comes", "I will come and beat your delivery boy", "i will kill your delivery boy"])
def test_threats_reach_a_person(text):
    chat = Chat()
    chat.say(text)
    assert chat.state["status"] == "ops"


@pytest.mark.parametrize("text", ["I will come and take the parcel", "I will hit the road tomorrow evening", "beat the traffic, come tomorrow morning"])
def test_these_are_not_threats(text):
    assert not understand(text, THURSDAY).threat


@pytest.mark.parametrize("text", ["tomorrow or saturday evening", "saturday or tomorrow evening", "kal ya saturday shaam", "कल या शनिवार शाम"])
def test_two_days_on_offer_are_asked_about(text):
    chat = Chat()
    chat.say(text)
    assert "day" not in chat.state["plan"] and chat.state["awaiting"] == "when"


@pytest.mark.parametrize("text,day", [("tomorrow, friday evening", 25), ("saturday evening", 26), ("not tomorrow, saturday evening", 26)])
def test_one_clear_day_still_works(text, day):
    assert understand(text, THURSDAY).day == date(2026, 12, day)


def test_a_failed_pincode_check_does_not_log_the_pincode(caplog):
    chat = Chat("ADDRESS_ISSUE")
    real = chat.fake.handler
    chat.tms._http = httpx.Client(base_url="http://tms", transport=httpx.MockTransport(
        lambda r: httpx.Response(500, json={}) if "/pincodes/" in r.url.path else real(r)))
    with caplog.at_level(logging.WARNING):
        chat.say("flat 9, MG Road, 560001")
    assert "pincodes/*" in caplog.text and "560001" not in caplog.text
