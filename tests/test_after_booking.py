"""Found on the live app: a booked chat was asked for a day again after the desk gave it back."""
import pytest

from tests.helpers import Chat
from tests.test_web import Site


def booked_site():
    site = Site()
    awb, cid, _ = site.chat()
    site.agent.reply(cid, "tomorrow evening")
    site.agent.reply(cid, "yes")
    return site, awb, cid


def test_giving_back_a_booked_chat_keeps_the_booking():
    site, awb, cid = booked_site()
    desk = site.visitor("desk")
    desk.post(f"/inbox/{awb}/take-over")
    assert "25 Dec, evening" in desk.get(f"/inbox/{awb}").text
    desk.post(f"/inbox/{awb}/give-back")
    assert site.store.shipment(awb)["status"] == "booked"
    assert site.agent.remind(cid) == []
    assert "is booked for" in site.agent.reply(cid, "my order is booked")[0]
    assert site.fake.ships[awb]["timeline"] == ["reattempt"]


def test_giving_back_a_returned_chat_does_not_ask_for_a_day():
    site = Site()
    awb, cid, _ = site.chat()
    site.agent.reply(cid, "I don't want it")
    site.agent.reply(cid, "yes")
    desk = site.visitor("desk")
    desk.post(f"/inbox/{awb}/take-over")
    desk.post(f"/inbox/{awb}/give-back")
    assert site.store.shipment(awb)["status"] == "returned" and site.agent.remind(cid) == []


@pytest.mark.parametrize("lang,text", [("en", "my order is booked"), ("hinglish", "Mera order book hai"), ("en", "what about my order")])
def test_a_booked_customer_hears_the_booking_not_the_question(lang, text):
    chat = Chat(lang=lang)
    chat.say("tomorrow evening", "yes")
    assert "book" in chat.say(text) and chat.state["awaiting"] is None
    chat.say("change it to morning", "yes")
    assert chat.ship["next_attempt"] == {"date": "2026-12-25", "slot": "morning"}


def test_link_checkers_may_use_head():
    assert Site().visitor().head("/").status_code == 200


def test_the_order_card_follows_the_payment_change():
    site = Site()
    _, cid, token = site.chat("COD_NOT_READY")
    browser = site.visitor("desk")
    assert ">on delivery<" in browser.get(f"/c/{token}").text
    site.agent.reply(cid, "I will pay online")
    assert not browser.get(f"/c/{token}/messages").json()["online"]          # not before the customer confirms
    site.agent.reply(cid, "yes")
    assert ">to pay online<" in browser.get(f"/c/{token}").text and browser.get(f"/c/{token}/messages").json()["online"]
