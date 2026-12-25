import json

import httpx
import pytest

from backend.config import Settings
from backend.db.store import Store
from backend.services.language.parser import Signals
from backend.services.llm import LLMReader, Meaning
from backend.services.masking import looks_like_address, mask
from backend.services.merge import merge
from tests.helpers import Chat


def reader_that_says(intent, evidence, seen=None, provider="anthropic"):
    text = json.dumps({"intent": intent, "evidence": evidence})

    def answer(request):
        if seen is not None:
            seen.append(request.content.decode())
        if provider == "gemini":
            return httpx.Response(200, json={"steps": [{"type": "model_output", "content": [{"type": "text", "text": text}]}],
                                             "usage": {"total_input_tokens": 50, "total_output_tokens": 9}})
        return httpx.Response(200, json={"content": [{"type": "text", "text": text}],
                                         "usage": {"input_tokens": 50, "output_tokens": 9}})
    settings = Settings(llm_provider=provider, llm_model="m", llm_api_key="k")
    return LLMReader(settings, Store(), httpx.MockTransport(answer))


@pytest.mark.parametrize("text,hidden", [
    ("call me on 98765 43210", "43210"), ("mera number +91-9876543210 hai", "98765"), ("pin ४०००२१", "400021"),
    ("mail a.b@x.com", "a.b@x"), ("Rahul here", "rahul")])
def test_mask_removes_personal_data(text, hidden):
    assert hidden not in mask(text, "Rahul")


def test_short_numbers_survive_masking():
    assert mask("kal 5 baje, 26/12") == "kal 5 baje, 26/12"


@pytest.mark.parametrize("text", ["Flat 302 Shanti Apartments", "gali no 5 laxmi nagar", "மகன் வீட்டு எண் 12"])
def test_addresses_are_recognised(text):
    assert looks_like_address(text)


def test_nothing_private_reaches_the_llm():
    seen = []
    chat = Chat("ADDRESS_ISSUE", reader=reader_that_says("unclear", "x", seen))
    chat.say("Flat 302, Shanti Apartments, near SBI ATM, 400021", "yes", "call me on 9876543210 please Kavya")
    sent = " ".join(seen)
    assert seen and not any(x in sent for x in ("Shanti", "shanti", "400021", "9876543210", "kavya", "Kavya", "9876504321"))


@pytest.mark.parametrize("text", ["STOP", "yes", "haan", "400021", "Flat 9, MG Road, 560001"])
def test_llm_is_skipped_when_rules_are_enough(text):
    seen = []
    chat = Chat(reader=reader_that_says("deliver", "x", seen))
    chat.say(text)
    assert seen == []


def test_llm_helps_with_a_message_the_rules_do_not_know():
    text = "I have decided against keeping this"
    assert "return" not in Chat().say(text)
    assert "return this order" in Chat(reader=reader_that_says("refuse", "decided against")).say(text)


def test_disagreement_about_return_asks_instead_of_guessing():
    chat = Chat(reader=reader_that_says("refuse", "bring it back"))
    chat.say("tomorrow evening bring it back")
    assert chat.state["awaiting"] == "choice" and chat.ship["timeline"] == []


def test_invented_evidence_is_rejected():
    assert reader_that_says("refuse", "cancel my order").classify("c", "hello there", "when") is None


@pytest.mark.parametrize("answer", [
    lambda r: httpx.Response(500), lambda r: httpx.Response(200, json={}), lambda r: httpx.Response(200, text="oops")])
def test_llm_failure_falls_back_to_rules(answer):
    reader = LLMReader(Settings(llm_provider="gemini", llm_model="m", llm_api_key="k"), Store(), httpx.MockTransport(answer))
    chat = Chat(reader=reader)
    chat.say("please come tomorrow evening", "yes")
    assert chat.ship["timeline"] == ["reattempt"]


def test_gemini_answer_is_parsed_and_counted():
    reader = reader_that_says("deliver", "bring", provider="gemini")
    assert reader.classify("c", "bring it", "when") == Meaning("deliver", "bring")
    assert reader.store.one("SELECT input_tokens AS n FROM llm_usage")["n"] == 50


def test_daily_cap_stops_calls():
    reader = reader_that_says("deliver", "bring")
    reader.settings = Settings(llm_provider="anthropic", llm_model="m", llm_api_key="k", llm_daily_cap=1)
    assert reader.classify("c", "bring it", "when") and reader.classify("c", "bring it", "when") is None


@pytest.mark.parametrize("signals,intent,evidence,check", [
    ({"day": 1}, "off_topic", "score", lambda s: s.day is None),
    ({"day": 1, "slot": "evening"}, "off_topic", "x", lambda s: s.day),
    ({"refuse": True}, "deliver", "x", lambda s: s.conflict),
    ({}, "opt_out", "stop messages", lambda s: s.opt_out),
    ({}, "opt_out", "leave me", lambda s: s.abuse and not s.opt_out),
    ({}, "wants_human", "x", lambda s: s.human)])
def test_merge(signals, intent, evidence, check):
    s = Signals(**signals)
    merge(s, Meaning(intent, evidence))
    assert check(s)


def test_a_failing_llm_is_left_alone_for_a_minute():
    calls = []

    def slow(request):
        calls.append(1)
        raise httpx.ReadTimeout("slow", request=request)

    reader = LLMReader(Settings(llm_provider="gemini", llm_model="m", llm_api_key="k"), Store(), httpx.MockTransport(slow))
    assert [reader.classify("c", "hello", "when") for _ in range(6)] == [None] * 6
    assert len(calls) == 3
    reader.resume_at = 0
    reader.classify("c", "hello", "when")
    assert len(calls) == 4
