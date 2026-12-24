"""One test for each bug found in the QA round of 25 December."""
import pytest

from backend.services.language.parser import understand
from tests.helpers import THU_10AM, Chat
from tests.test_web import Site

TODAY = THU_10AM.date()          # Thursday 24 December
VAGUE = ["ok wait", "is it ok?", "ok let me ask my wife", "yes?", "haan ruko", "right, I need to check", "hmm ok", "👍👎",
         "yes but", "ok ek minute", "haan lekin", "theek hai, soch ke batata hoon", "ஆம், ஆனால்", "हाँ, रुको", "ok tell me more about your company"]


@pytest.mark.parametrize("text", VAGUE)
@pytest.mark.parametrize("reason,first", [("CUSTOMER_NOT_REACHABLE", "tomorrow evening"), ("CUSTOMER_REFUSED", "return it"),
                                          ("ADDRESS_ISSUE", "Flat 5, Rose Villa, 411021")])
def test_vague_replies_never_write(reason, first, text):
    chat = Chat(reason)
    chat.say(first, text)
    assert chat.ship["timeline"] == []
    chat.say("yes")
    assert len(chat.ship["timeline"]) == 1 and chat.ship["address"].get("landmark") is None


@pytest.mark.parametrize("text", ["yes", "Yes, correct", "ok", "haan", "haan ji", "haan bhai sahi hai", "yes please", "ok done", "👍",
                                  "yes that's right, thank you", "bilkul", "हाँ, सही है", "ஆம், சரி", "yes book it", "haan kar do", "ok thanks bhai"])
def test_clear_replies_still_confirm(text):
    chat = Chat()
    chat.say("tomorrow evening", text)
    assert chat.ship["timeline"] == ["reattempt"]


def test_a_question_about_returning_does_not_return():
    chat = Chat("CUSTOMER_REFUSED")
    chat.say("return it", "should I cancel it?")
    assert chat.ship["timeline"] == []


@pytest.mark.parametrize("text,line1,day,slot", [
    ("deliver tomorrow evening to Flat 3, Sea View, 400050", "Flat 3, Sea View", "2026-12-25", "evening"),
    ("kal shaam Flat 3 Sea View 400050 pe bhej do", "Flat 3 Sea View", "2026-12-25", "evening"),
    ("Flat 3, Sea View, 400050, 26 dec 5 baje ke baad", "Flat 3, Sea View", "2026-12-26", "evening"),
    ("Morning Glory Apartments, Flat 3, 400050", "Morning Glory Apartments, Flat 3", None, None),
    ("House 4, Sunday Market Road, 400050", "House 4, Sunday Market Road", None, None),
    ("Sunday Market Road, House 4, 400050", "Sunday Market Road, House 4", None, None),
    ("Flat 2, Call Centre Building, 400050", "Flat 2, Call Centre Building", None, None),
    ("Send to 12 MG Road 400050 on Saturday morning", "12 MG Road", "2026-12-26", "morning"),
    ("Flat 5, 400021 not 411021", "Flat 5", None, None), ("Flat 5, 400021 nahi 411021 hai", "Flat 5", None, None),
    ("Flat 3, Sea View, 400050, call me on 9876543210", "Flat 3, Sea View", None, None),
])
def test_a_time_next_to_an_address(text, line1, day, slot):
    chat = Chat("ADDRESS_ISSUE")
    chat.say(text)
    plan = chat.state["plan"]
    assert (plan["address"]["line1"], plan.get("day"), plan.get("slot")) == (line1, day, slot)



def test_giving_back_during_a_pending_write_keeps_the_booking():
    site = Site()
    awb, cid, _ = site.chat()
    site.agent.reply(cid, "tomorrow evening")
    site.fake.pick_fault = lambda: "500"
    site.agent.reply(cid, "yes")
    site.fake.pick_fault = lambda: None
    desk = site.visitor("desk")
    desk.post(f"/inbox/{awb}/take-over")
    desk.post(f"/inbox/{awb}/give-back")
    site.worker.retry_writes()
    assert site.fake.ships[awb]["timeline"] == ["reattempt"] and site.store.pending_writes() == []


def test_agent_stays_silent_when_a_pending_write_finishes_after_takeover():
    site = Site()
    awb, cid, _ = site.chat()
    site.agent.reply(cid, "tomorrow evening")
    site.fake.pick_fault = lambda: "500"
    site.agent.reply(cid, "yes")
    site.fake.pick_fault = lambda: None
    site.visitor("desk").post(f"/inbox/{awb}/take-over")
    site.worker.retry_writes()
    assert site.fake.ships[awb]["timeline"] == ["reattempt"] and site.store.shipment(awb)["status"] == "with_desk"
    assert site.agent.reply(cid, "can you make it saturday morning") == []


def test_two_pincodes_are_asked_about():
    chat = Chat("ADDRESS_ISSUE")
    assert "pincode" in chat.say("Flat 9, Lake Road, 400021 or 411021")
    chat.say("400021", "yes")
    assert (chat.ship["address"]["line1"], chat.ship["address"]["pincode"]) == ("Flat 9, Lake Road", "400021")


@pytest.mark.parametrize("reason,turns,want", [
    ("CUSTOMER_REFUSED", ["return it", "no wait deliver it tomorrow evening"], ("2026-12-25", "evening")),
    ("CUSTOMER_NOT_REACHABLE", ["tomorrow evening", "no saturday evening"], ("2026-12-26", "evening")),
    ("CUSTOMER_NOT_REACHABLE", ["kal shaam nahi, subah"], ("2026-12-25", "morning")),
])
def test_no_with_a_new_time(reason, turns, want):
    chat = Chat(reason)
    chat.say(*turns)
    assert (chat.state["plan"].get("day"), chat.state["plan"].get("slot")) == want


@pytest.mark.parametrize("text,fine", [
    ("purana address hi sahi hai", True), ("wahi address rakho", True), ("पुराना पता ही सही है", True),
    ("address sahi nahi hai", False), ("address sahi karo", False), ("पता सही नहीं है", False)])
def test_old_address_is_fine(text, fine):
    assert understand(text, TODAY).address_ok is fine


@pytest.mark.parametrize("text", ["pls stop msging", "band karo messages", "band karo ye sab messages", "बंद करो मैसेज"])
def test_more_ways_to_say_stop(text):
    chat = Chat()
    chat.say(text)
    assert chat.ship["opted_out"] is True


def test_staff_cannot_write_as_a_live_customer():
    site = Site()
    _, cid, token = site.chat(source="live")
    desk = site.visitor("desk")
    assert "Read only" in desk.get(f"/c/{token}").text and desk.get(f"/c/{token}/messages").json()["buttons"] == []
    assert desk.post(f"/c/{token}/messages", data={"text": "yes"}).status_code == 403
    assert [m["sender"] for m in site.store.messages(cid)] == ["agent"]


def test_customer_who_fixed_the_address_but_chose_no_slot_is_reminded():
    site = Site()
    awb, cid, _ = site.chat("ADDRESS_ISSUE")
    for text in ("Flat 5, Rose Villa, 411021", "yes"):
        site.agent.reply(cid, text)
    for status in ("updated", "needs_person"):
        site.store.query("UPDATE conversations SET last_in_at='2026-12-24T03:59:00.000+00:00', last_out_at='2026-12-24T04:00:00.000+00:00'")
        site.worker.remind()
        assert site.store.shipment(awb)["status"] == status


def test_a_booked_customer_is_not_reminded():
    chat = Chat()
    chat.say("tomorrow evening", "yes")
    assert chat.agent.remind(chat.cid) == []


@pytest.mark.parametrize("text,days,slot", [
    ("25 ko", 1, None), ("tomorrow between 2 and 4", 1, "afternoon"), ("tomorow evng", 1, "evening"), ("kl shaam", 1, "evening"),
    ("tom morning", 1, "morning"), ("kal 9 se 11 baje", 1, "morning")])
def test_small_gaps(text, days, slot):
    s = understand(text, TODAY)
    assert ((s.day - TODAY).days, s.slot) == (days, slot)


def test_metrics_headline_uses_real_counts():
    site = Site()
    ids = [site.chat()[1] for _ in range(4)]
    for text in ("tomorrow evening", "yes"):
        site.agent.reply(ids[0], text)
    assert "1 of 4 customers" in site.visitor("admin").get("/metrics").text
