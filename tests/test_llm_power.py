"""A wrong LLM label may cost one extra question. It must never act on its own."""
import json
from datetime import datetime

import httpx
import pytest

from backend.config import Settings
from backend.db.store import Store
from backend.services.llm import INTENTS, LLMReader, Meaning
from backend.services.planning import IST
from backend.services.worker import Worker
from tests.helpers import Chat


class WrongReader:
    """Always gives the same label, whatever the customer wrote."""
    enabled = True

    def __init__(self, intent):
        self.intent = intent

    def classify(self, cid, masked, question):
        return Meaning(self.intent, masked)


BEFORE = {"when": [], "slot": ["tomorrow"], "confirm": ["tomorrow evening"], "return": ["I don't want it"],
          "booked": ["tomorrow evening", "yes"], "address": ["flat 9, MG Road, 560001"]}
MESSAGES = ["send it again?", "why was the delivery so late", "the delivery boy was very rude", "I am at the bus stop",
            "you sent me a message", "wow great service, truly amazing", "cricket score kya hai", "hmm", "office se aane ke baad"]


@pytest.mark.parametrize("intent", INTENTS)
@pytest.mark.parametrize("place", BEFORE)
def test_a_wrong_label_never_writes_or_closes(intent, place):
    for text in MESSAGES:
        chat = Chat(reader=None)
        chat.say(*BEFORE[place])
        chat.agent.reader = WrongReader(intent)
        done = list(chat.ship["timeline"])
        chat.say(text)
        assert chat.ship["timeline"] == done, text
        assert chat.state["status"] in ("open", "resolved", "ops"), text


def test_a_refusal_only_the_llm_saw_needs_a_yes():
    chat = Chat(reader=WrongReader("refuse"))
    assert "return" in chat.say("I have decided against keeping this").lower()
    assert chat.ship["timeline"] == []
    chat.say("yes")
    assert chat.ship["timeline"] == ["rto"]


def test_a_wrong_refusal_does_not_lose_the_plan():
    chat = Chat()
    chat.say("tomorrow evening")
    chat.agent.reader = WrongReader("refuse")
    chat.say("cricket score kya hai")
    chat.agent.reader = None
    assert "evening" in chat.say("no, deliver it")
    chat.say("yes")
    assert chat.ship["next_attempt"] == {"date": "2026-12-25", "slot": "evening"}


def test_stop_seen_only_by_the_llm_tells_how_to_stop():
    chat = Chat(reader=WrongReader("opt_out"))
    assert "STOP" in chat.say("kindly cease this correspondence")
    chat.say("STOP")
    assert chat.ship["opted_out"] is True


@pytest.mark.parametrize("body", [
    [], None, "x", 5, {"steps": None}, {"steps": [None]}, {"steps": [[]]}, {"steps": [{"type": "model_output", "content": None}]},
    {"steps": [{"type": "model_output", "content": [{"text": None}]}]}, {"steps": [], "usage": None},
    {"steps": [], "usage": {"total_input_tokens": {"a": 1}}}, {"steps": [], "usage": {"total_input_tokens": "many"}},
    {"steps": [{"type": "model_output", "content": [{"text": '{"intent": ["x"], "evidence": {}}'}]}]},
    {"steps": [{"type": "model_output", "content": [{"text": '{"a":' * 100_000 + "}"}]}]}])
def test_strange_llm_answers_never_break_the_chat(body):
    reader = LLMReader(Settings(llm_provider="gemini", llm_model="m", llm_api_key="k"), Store(),
                       httpx.MockTransport(lambda r: httpx.Response(200, content=json.dumps(body))))
    assert Chat(reader=reader).say("please help me with this one")


# ---- the other bugs from the third QA round

def at(hour, minute=0, day=24):
    return datetime(2026, 12, day, hour, minute, tzinfo=IST)


@pytest.mark.parametrize("later,day", [(at(20, 5), 25), (at(10, day=25), 25), (at(21, day=25), 26)])
def test_a_slot_that_ended_before_the_yes_is_asked_again(later, day):
    chat = Chat(now=at(19, 55))
    chat.say("today evening")
    chat.now = later
    chat.fake.today = later.date()
    assert "?" in chat.say("yes") and chat.ship["timeline"] == []
    chat.say("yes")
    assert chat.ship["next_attempt"] == {"date": f"2026-12-{day}", "slot": "evening"}


@pytest.mark.parametrize("landed", [False, True])
def test_a_late_retry_does_not_book_a_finished_slot(landed):
    chat = Chat(now=at(19, 50))
    chat.say("today evening")
    chat.fake.pick_fault = lambda: "500"
    chat.say("yes")
    chat.fake.pick_fault = lambda: None
    if landed:
        chat.ship["next_attempt"] = {"date": "2026-12-24", "slot": "evening"}
    chat.now = at(20, 5)
    texts = chat.agent.resume(chat.cid)
    assert chat.ship["timeline"] == []
    assert chat.state["status"] == "resolved" if landed else "?" in texts[0]


def test_a_rejected_pincode_check_does_not_break_the_chat():
    chat = Chat("ADDRESS_ISSUE")
    real = chat.fake.handler
    chat.tms._http = httpx.Client(base_url="http://tms", transport=httpx.MockTransport(
        lambda r: httpx.Response(422, json={"error": {"code": "BAD", "message": "no"}}) if "/pincodes/" in r.url.path else real(r)))
    assert "560001" in chat.say("flat 9, MG Road, 560001")


@pytest.mark.parametrize("text,day,slot", [
    ("Cancel the evening slot idea, morning tomorrow is better", 25, "morning"), ("send it back to me tomorrow evening", 25, "evening")])
def test_these_are_not_returns(text, day, slot):
    chat = Chat()
    chat.say(text, "yes")
    assert chat.ship["next_attempt"] == {"date": f"2026-12-{day}", "slot": slot}


@pytest.mark.parametrize("text", ["cancel it", "cancel my order", "cancel the delivery", "send it back", "send it back to the seller"])
def test_these_are_still_returns(text):
    chat = Chat()
    chat.say(text)
    assert chat.state["awaiting"] == "confirm_rto"


def test_a_long_retry_after_does_not_hold_a_new_chat():
    chat = Chat()
    chat.fake.add("A2", "CUSTOMER_NOT_REACHABLE", "en")
    chat.tms._http = httpx.Client(base_url="http://tms", transport=httpx.MockTransport(
        lambda r: httpx.Response(429, headers={"Retry-After": "7200"})))
    started = chat.clock()
    with pytest.raises(Exception, match="429"):
        chat.agent.start("k", "A2")
    assert chat.clock() - started < 25


def test_a_retry_with_a_long_wait_gives_up():
    chat = Chat()
    chat.say("tomorrow evening")
    chat.fake.pick_fault = lambda: "500"
    chat.say("yes")
    chat.tms._http = httpx.Client(base_url="http://tms", transport=httpx.MockTransport(
        lambda r: httpx.Response(429, headers={"Retry-After": "7200"})))
    started = chat.clock()
    chat.agent.resume(chat.cid)
    assert chat.clock() - started < 75 and chat.state["awaiting"] == "writing"


def test_time_limits_can_be_nested():
    chat = Chat()
    with chat.tms.time_limit(10):
        with chat.tms.time_limit(100):
            assert chat.tms._local.deadline == chat.clock() + 10
        assert chat.tms._local.deadline == chat.clock() + 10
    assert chat.tms._local.deadline == float("inf")


def test_one_broken_ndr_does_not_stop_the_import():
    chat = Chat()
    chat.fake.add("B1", "CUSTOMER_NOT_REACHABLE", "en")
    good = dict(chat.fake.ndrs[-1])
    worker = Worker(Settings(), chat.store, chat.agent)
    worker._import([{**good, "awb": "X1", "customer": None}, {"awb": "X2"}, None, good])
    assert chat.store.shipment("B1")


def test_a_test_hook_chat_does_not_replace_a_live_one():
    chat = Chat()
    chat.say("tomorrow evening")
    before = chat.store.shipment("A1")
    hook, _ = chat.agent.start("k", "A1", source="eval")
    chat.agent.reply(hook, "I want to talk to a manager")
    assert chat.store.shipment("A1") == before


def test_a_desk_booking_finished_later_keeps_the_desk_name():
    from backend.services.desk import Desk
    chat = Chat()
    desk = Desk(chat.agent)
    desk.take_over(chat.cid, "desk")
    chat.fake.pick_fault = lambda: "500"
    desk.book(chat.cid, "desk", "2026-12-25", "evening")
    chat.fake.pick_fault = lambda: None
    chat.agent.resume(chat.cid)
    done = [e["detail"]["by"] for e in chat.store.events("A1") if e["kind"] == "write_done"]
    assert done == ["desk"]
