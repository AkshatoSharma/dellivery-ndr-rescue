"""Messages found while trying the app by hand."""
from datetime import date

import pytest

from backend.services.language.parser import understand
from tests.helpers import Chat

TODAY = date(2026, 12, 25)


@pytest.mark.parametrize("text,days", [
    ("10 din baad shaam ko bhejna", 10), ("15 days later", 15), ("after 10 days", 10), ("10 दिन बाद", 10), ("दस दिन बाद", 10),
    ("10 நாள் கழித்து", 10), ("ek hafte baad", 7), ("2 hafte baad", 14), ("in 2 weeks", 14), ("एक हफ्ते बाद", 7),
    ("do din baad", 2), ("in 3 days", 3), ("I was away 10 days, come tomorrow", 1), ("10 din se wait kar raha hu, kal bhejo", 1),
])
def test_days_from_now(text, days):
    assert (understand(text, TODAY).day - TODAY).days == days


@pytest.mark.parametrize("text,human", [
    ("kisi insaan se baat karao", True), ("baat karao", True), ("connect me to a person", True),
    ("transfer to an executive", True), ("ghar pe baat karke batata hoon", False), ("I will talk to my wife", False),
])
def test_asking_for_a_person(text, human):
    assert understand(text, TODAY).human is human


def test_a_far_date_becomes_the_last_allowed_day():
    chat = Chat(lang="hinglish")
    text = chat.say("10 din baad shaam ko bhejna")
    assert "Saturday 26 Dec" in text and chat.ship["timeline"] == []


@pytest.mark.parametrize("text", ["Take me off your list", "I do not want to hear from this number again", "dont want to hear from you"])
def test_plain_ways_to_say_stop(text):
    chat = Chat()
    chat.say(text)
    assert chat.ship["opted_out"] is True


@pytest.mark.parametrize("text,slot", [
    ("Saturday before 11", "morning"), ("I get off work at 6 tomorrow", "evening"), ("First thing tomorrow", "morning"),
    ("after 2 days", None), ("deliver at 12 MG Road", None), ("come after 26 dec", None)])
def test_an_hour_without_am_or_pm(text, slot):
    assert understand(text, TODAY).slot == slot


@pytest.mark.parametrize("text", ["I would rather speak with staff", "mujhse phone pe baat kar lo yaar"])
def test_more_ways_to_ask_for_a_person(text):
    assert understand(text, TODAY).human
