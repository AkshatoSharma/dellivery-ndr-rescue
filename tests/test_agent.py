"""Whole conversations, checked by what ends up in the TMS."""
import json
import re
from datetime import datetime
from pathlib import Path

import pytest

from backend.services.language.replies import LANGS, T
from backend.services.planning import IST, quick_replies
from tests.helpers import Chat

THU_10AM = datetime(2026, 12, 24, 10, 0, tzinfo=IST)     # "parso" = Saturday, Sunday = +3
N, F, A, C, R = ("CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED", "ADDRESS_ISSUE", "COD_NOT_READY",
                 "CUSTOMER_REFUSED")


def booked(day, slot):
    return {"date": f"2026-12-{day}", "slot": slot}


@pytest.mark.parametrize("reason,lang,turns,day,slot", [
    (N, "en", ["not tomorrow, day after tomorrow morning", "yes"], 26, "morning"),
    (N, None, ["kal nahi, parso shaam", "haan"], 26, "evening"),
    (N, "hi", ["कल नहीं, परसों सुबह", "हाँ"], 26, "morning"),
    (N, "ta", ["நாளை வேண்டாம், நாளை மறுநாள் காலை", "ஆம்"], 26, "morning"),
    (N, "ta", ["naalai maalai vaanga", "aama"], 25, "evening"),
    (N, None, ["kal", "shaam", "nahi, subah", "haan"], 25, "morning"),
    (N, "en", ["You idiots, bring it tomorrow evening", "yes"], 25, "evening"),
    (N, "en", ["tomorrow evening", "yes but morning", "yes"], 25, "morning"),
    (N, "en", ["tomorrow evening", "yes", "can you change it to morning", "yes"], 25, "morning"),
    (N, "en", ["next week", "evening", "yes"], 26, "evening"),            # clamped: 27th is a Sunday
    (F, "hi", ["रविवार को सुबह", "हाँ"], 26, "morning"),
    (R, "en", ["I never ordered this", "no wait, my brother ordered it", "tomorrow evening", "yes"], 25, "evening"),
    (R, None, ["dobara bhej do", "kal shaam", "haan"], 25, "evening"),
    (C, "en", ["No, I will pay cash", "Friday evening", "ok"], 25, "evening"),
    (A, "en", ["Tomorrow evening", "My address is correct", "yes"], 25, "evening"),
    (N, None, ["Aaj match kaun jeeta?", "kal shaam", "haan"], 25, "evening"),
])
def test_books_the_right_slot(reason, lang, turns, day, slot):
    chat = Chat(reason, lang)
    chat.say(*turns)
    assert chat.ship["next_attempt"] == booked(day, slot)
    assert chat.state["status"] == "resolved"


def test_sunday_from_friday_moves_to_monday():
    chat = Chat(now=datetime(2026, 12, 25, 10, tzinfo=IST))
    assert "Sunday" in chat.say("day after tomorrow evening")
    chat.say("yes")
    assert chat.ship["next_attempt"] == booked(28, "evening")


def test_slot_already_over_today_is_not_booked():
    chat = Chat(now=datetime(2026, 12, 24, 15, tzinfo=IST))
    chat.say("today morning", "yes")
    assert chat.ship["next_attempt"] == booked(25, "morning")


@pytest.mark.parametrize("turns", [
    ["tomorrow evening"], ["kal ya parso shaam"], ["tomorrow evening", "no"],
    ["tomorrow evening", "yes if you give 10% off"], ["What is the cricket score today?"],
    ["I don't want it"], ["useless idiots, stop wasting my time"], ["give me a refund"],
])
def test_writes_nothing_without_a_clear_yes(turns):
    chat = Chat()
    chat.say(*turns)
    assert chat.ship["timeline"] == []


@pytest.mark.parametrize("turns,line1,landmark,pin,city", [
    (["The pincode is wrong, it should be 400021", "near SBI ATM", "yes"], "108, Civil Lines", "SBI ATM", "400021", "Mumbai"),
    (["B-17, Green Park, near SBI ATM, 999999", "400021", "haan"], "B-17, Green Park", "SBI ATM", "400021", "Mumbai"),
    (["Flat 5, Rose Villa", "411021", "no landmark", "yes"], "Flat 5, Rose Villa", None, "411021", "Pune"),
    (["Flat 5, Rose Villa, near City Mall 411021", "No, the landmark is Hanuman temple", "yes"],
     "Flat 5, Rose Villa", "Hanuman temple", "411021", "Pune"),
    (["வீட்டு எண் 12, காந்தி தெரு", "641012", "பள்ளி அருகில்", "ஆம்"], "வீட்டு எண் 12, காந்தி தெரு", "பள்ளி", "641012", "Coimbatore"),
    (["address changed, new address Flat 9, Lake Road, near City Mall, 400021", "yes"], "Flat 9, Lake Road", "City Mall", "400021", "Mumbai"),
])
def test_address(turns, line1, landmark, pin, city):
    chat = Chat(A)
    chat.say(*turns)
    assert chat.ship["address"] == {"line1": line1, "landmark": landmark, "pincode": pin, "city": city}
    assert chat.ship["timeline"] == ["address"]


def test_address_and_slot_in_one_message_need_one_yes():
    chat = Chat(A)
    chat.say("House 14, Kamaraj Nagar, Hanuman temple ke paas, 400021, kal shaam ko bhej do", "haan")
    assert chat.ship["timeline"] == ["address", "reattempt"]


def test_prepaid_then_slot():
    chat = Chat(C)
    assert "https://pay" in chat.say("yes", "yes")
    chat.say("tomorrow morning", "yes")
    assert chat.ship["timeline"] == ["payment-mode", "reattempt"]


@pytest.mark.parametrize("lang,turns", [
    ("en", ["return", "yes"]), ("hi", ["वापस", "हाँ"]), ("en", ["No", "yes"]), ("ta", ["வேண்டாம்", "ஆம்"]),
    ("en", ["I never ordered this", "I said cancel it"])])
def test_refusal_becomes_rto_after_one_check(lang, turns):
    chat = Chat(R, lang)
    chat.say(*turns)
    assert chat.ship["timeline"] == ["rto"]


def test_after_rto_a_person_takes_over():
    chat = Chat(R)
    chat.say("cancel it", "yes", "actually deliver it tomorrow evening")
    assert chat.ship["timeline"] == ["rto"] and chat.state["status"] == "ops"


@pytest.mark.parametrize("text", ["STOP", "stop.", "Please stop messaging me", "stop bhejna band karo",
                                  "मुझे मैसेज मत भेजो", "மெசேஜ் அனுப்பாதீர்கள்", "unsubscribe",
                                  "mat bhejo message mujhe", "मुझे मैसेज नहीं चाहिए"])
def test_stop_is_final(text):
    chat = Chat()
    assert chat.say(text) == T["opted_out"][chat.state["lang"]]
    assert chat.say("hello?") == "" and chat.agent.remind(chat.cid) == []
    assert chat.ship["opted_out"] is True


def test_stop_works_even_when_the_tms_is_down():
    chat = Chat()
    chat.fake.pick_fault = lambda: "500"
    chat.say("STOP")
    assert chat.state["status"] == "opted_out" and chat.store.pending_writes() == [chat.cid]
    chat.fake.pick_fault = lambda: None
    chat.agent.resume(chat.cid)
    assert chat.ship["opted_out"] and chat.store.pending_writes() == []


def test_opted_out_shipment_is_never_messaged():
    chat = Chat()
    chat.ship["opted_out"] = True
    assert chat.agent.start("k", "A1")[1] == []


def test_abuse_closes_politely_and_customer_can_come_back():
    chat = Chat()
    chat.say("useless company")
    assert chat.state["status"] == "closed"
    chat.say("sorry, tomorrow morning", "yes")
    assert chat.ship["next_attempt"] == booked(25, "morning")


def test_three_confusing_messages_go_to_ops():
    chat = Chat()
    chat.say("blah", "blah blah", "xyz")
    assert chat.state["status"] == "ops"
    assert chat.say("hello") == ""                       # the agent stays out of a person's chat


def test_lost_response_books_once():
    chat = Chat()
    chat.say("tomorrow evening")
    chat.fake.faults = [None, "lost", "lost500"]
    assert "booked" in chat.say("yes")
    assert chat.ship["timeline"] == ["reattempt"]


def test_outage_during_write_is_finished_later_with_the_same_decision():
    chat = Chat()
    chat.say("tomorrow evening")
    chat.fake.faults = [None] + ["500"] * 7
    chat.say("yes")
    assert chat.state["awaiting"] == "writing" and chat.ship["timeline"] == []
    chat.fake.faults = []
    assert "booked" in chat.say("hello?")
    assert chat.ship["timeline"] == ["reattempt"]


def test_timeline_explains_the_booking_without_personal_data():
    chat = Chat(A)
    chat.say("Flat 302, Shanti Apartments, near SBI ATM, 400021", "yes")
    log = json.dumps(chat.store.events("A1"))
    assert "write_done" in log and "understood" in log
    for private in ("Shanti", "SBI ATM", "400021", "9876504321", "Kavya"):
        assert private not in log


def test_every_template_exists_in_every_language():
    for key, texts in T.items():
        assert set(texts) == set(LANGS), key


def test_no_word_mixes_hindi_and_tamil_letters():
    """The letters look alike, so a typo is invisible but stops a rule from matching."""
    for f in Path("backend/services/language").glob("*.py"):
        assert not re.search("[\u0904-\u0963][\u0b80-\u0bff]|[\u0b80-\u0bff][\u0904-\u0963]", f.read_text("utf-8")), f


@pytest.mark.parametrize("turns,ship", [
    (["26th evening", "yes, thanks. no need to call"], booked(26, "evening")),
    (["tomorrow morning", "Yes, not in the evening"], booked(25, "morning")),
    (["tomorrow morning", "ok, nahi"], None),
])
def test_yes_with_extra_words(turns, ship):
    chat = Chat()
    chat.say(*turns)
    assert chat.ship["next_attempt"] == ship


def test_stop_during_a_pending_booking_keeps_the_booking():
    chat = Chat()
    chat.say("tomorrow evening")
    chat.fake.pick_fault = lambda: "500"
    chat.say("yes")
    chat.say("STOP")
    chat.fake.pick_fault = lambda: None
    chat.agent.resume(chat.cid)
    assert chat.ship["timeline"] == ["reattempt", "opt-out"]
    assert chat.say("hello") == ""


def test_retry_gives_up_after_five_rounds_and_calls_the_desk():
    chat = Chat()
    chat.say("tomorrow evening")
    chat.fake.pick_fault = lambda: "500"
    chat.say("yes")
    for _ in range(4):
        chat.agent.resume(chat.cid)
    assert chat.state["status"] == "ops" and chat.store.pending_writes() == []


def test_reply_does_not_hang_when_the_tms_is_down():
    chat = Chat()
    chat.say("tomorrow evening")
    chat.fake.pick_fault = lambda: "500"
    before = chat.clock.now
    chat.say("yes")
    assert chat.clock.now - before <= 25


def test_saved_address_is_not_shown_in_full():
    assert "108" not in Chat(A).say("pincode is wrong, it should be 400021")


def test_landmark_is_invited_but_not_required():
    chat = Chat(A)
    assert "landmark" in chat.say("Flat 5, Rose Villa, 411021")
    chat.say("yes")
    assert chat.ship["timeline"] == ["address"]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("reason,setup", [(N, []), (C, []), (R, []), (N, ["tomorrow evening"]), (R, ["cancel it"])])
def test_every_button_is_understood(lang, reason, setup):
    probe = Chat(reason, lang)
    probe.say(*setup)
    state = {**probe.state, "lang": lang}
    for text in quick_replies(state, THU_10AM):
        chat = Chat(reason, lang)
        chat.say(*setup)
        chat.say(text)
        assert chat.state["confused"] == 0, text


def test_brand_that_does_not_allow_returns_goes_to_the_desk():
    chat = Chat(R)
    chat.store.save_brand("boAt", {"actions": ["reattempt"]})
    chat.say("cancel it")
    assert chat.state["status"] == "ops" and chat.ship["timeline"] == []


def test_phone_opt_out_covers_other_parcels_of_the_same_customer():
    chat = Chat(opt_out_scope="phone")
    chat.say("STOP")
    chat.fake.add("A2", N)
    assert chat.agent.start("k", "A2")[1] == []
