"""One test for each bug found in the second QA round."""
from datetime import date

import pytest

from backend.services.language.parser import understand
from backend.services.llm import Meaning
from backend.services.merge import merge
from tests.helpers import Chat

N, F, A, C, R = ("CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED", "ADDRESS_ISSUE", "COD_NOT_READY", "CUSTOMER_REFUSED")
TODAY = date(2026, 12, 24)
TYPED = "Flat 12, MG Road, 400021"


@pytest.mark.parametrize("first,reason", [("return it", R), ("tomorrow evening", N)])
@pytest.mark.parametrize("text", [
    "kal ya parso", "சரியில்லை", "address is correct", "पता सही है", "address sahi hai", "முகவரி சரி", "okay okay so what now",
    "haan haan zaroor aaoge tum", "हाँ हाँ ज़रूर आओगे", "ஆமாம் ஆமாம் வருவீங்க", "yeah right, like you'll come this time",
    "acha acha theek hai fir", "ok what happens next", "yes yes same story every day", "haan bolo", "correct it", "sahi kar do"])
def test_only_a_clear_yes_writes(first, reason, text):
    chat = Chat(reason)
    chat.say(first, text)
    assert chat.ship["timeline"] == []


@pytest.mark.parametrize("text", [
    "yes", "confirmed", "yes that's right", "ok thank you", "haan ji bilkul", "haan main ghar pe rahunga", "yes, tomorrow evening", "ya",
    "हाँ जी", "हाँ ठीक है", "ஆமாம்", "ஆம் சரி", "sari", "yes please deliver it", "👍"])
def test_a_clear_yes_still_books(text):
    chat = Chat()
    chat.say("tomorrow evening", text)
    assert chat.ship["timeline"] == ["reattempt"]


def test_yes_about_the_address_confirms_an_address():
    chat = Chat(A)
    chat.say(TYPED, "address sahi hai")
    assert chat.ship["timeline"] == ["address"]


@pytest.mark.parametrize("text", ["बस स्टॉप के पास", "मैं बस स्टॉप पर हूँ, कल शाम भेजो", "பஸ் ஸ்டாப் அருகில்", "bus stop ke paas"])
def test_a_bus_stop_is_not_stop(text):
    assert not understand(text, TODAY).opt_out


@pytest.mark.parametrize("text", ["स्टॉप", "ஸ்டாப்", "STOP!", "कृपया स्टॉप", "मैसेज बंद करो"])
def test_stop_in_every_language(text):
    assert understand(text, TODAY).opt_out


@pytest.mark.parametrize("text", ["this is ridiculous", "idk", "😂", "25", "acha", "hmm", "whatever man", "Lake Road"])
def test_stray_words_never_enter_the_address(text):
    chat = Chat(A)
    chat.say(TYPED, text)
    address = chat.state["plan"]["address"]
    assert address["line1"] == "Flat 12, MG Road" and not address.get("landmark")


@pytest.mark.parametrize("text,line1,landmark", [
    ("actually landmark is opposite Big Bazaar", "Flat 12, MG Road", "Opposite Big Bazaar"),
    ("koi landmark nahi", "Flat 12, MG Road", ""), ("flat number is 19 not 12", "Flat 19, MG Road", None),
    ("sorry, flat no 19", "Flat 19, MG Road", None), ("Hanuman Mandir", "Flat 12, MG Road", "Hanuman Mandir"),
    ("House 4, Lake Road, 400050", "House 4, Lake Road", None)])
def test_corrections_change_only_what_they_mention(text, line1, landmark):
    chat = Chat(A)
    chat.say(TYPED, text)
    address = chat.state["plan"]["address"]
    assert (address["line1"], address.get("landmark")) == (line1, landmark)


@pytest.mark.parametrize("pin,city", [("122002", "Gurugram"), ("380015", "Ahmedabad"), ("700016", "Kolkata"), ("682031", "Kochi")])
def test_city_comes_from_the_pincode(pin, city):
    chat = Chat(A)
    chat.say(f"Flat 9, MG Road, {pin}", "yes")
    assert chat.ship["address"]["city"] == city


def test_an_unknown_city_is_asked_for():
    chat = Chat(A)
    assert "Which city" in chat.say("Flat 9, MG Road, 415001")
    chat.say("Satara", "yes")
    assert chat.ship["address"]["city"] == "Satara"
    chat = Chat(A)
    chat.say("Flat 9, Sector 62, Noida 201301", "yes")
    assert chat.ship["address"]["city"] == "Noida"


def test_cash_replaces_online_payment():
    chat = Chat(C)
    chat.say("Pay online", "No, I will pay cash", "tomorrow evening", "yes")
    assert chat.ship["timeline"] == ["reattempt"] and chat.ship["payment_mode"] == "COD"
    assert understand("cash nahi hai", TODAY).cash is False


@pytest.mark.parametrize("text", ["kal shaam 6 ko aana", "Flat 12 ko kal shaam bhej do"])
def test_a_number_before_ko_does_not_beat_kal(text):
    assert understand(text, TODAY).day == date(2026, 12, 25)


@pytest.mark.parametrize("text", ["मकान 9, शिवाजी नगर, 411005, शनिवार सुबह", "வீட்டு எண் 9, காந்தி தெரு, 641012, சனிக்கிழமை காலை"])
def test_weekdays_after_an_address(text):
    chat = Chat(A)
    chat.say(text)
    plan = chat.state["plan"]
    assert (plan["day"], plan["slot"]) == ("2026-12-26", "morning") and plan["address"]["line1"].count(",") == 1


@pytest.mark.parametrize("reason,text", [(N, "ok"), (A, "yes"), (N, "I want it"), (C, "hmm wait")])
def test_no_endless_loop(reason, text):
    chat = Chat(reason)
    chat.say(text, text, text)
    assert chat.state["status"] == "ops"


@pytest.mark.parametrize("text", ["nothing, it's fine", "yes"])
def test_no_then_fine_shows_the_plan_again(text):
    chat = Chat()
    chat.say("tomorrow evening", "no")
    assert "25 Dec" in chat.say(text) and chat.ship["timeline"] == []


@pytest.mark.parametrize("text", ["मकान 9, शिवाजी नगर, 411005, मेरा नंबर 9876543210", "मकान 9, शिवाजी नगर, 411005, phone no: 9876543210"])
def test_phone_label_is_not_an_address(text):
    assert understand(text, TODAY, "address").line1 == "मकान 9, शिवाजी नगर"


@pytest.mark.parametrize("text", ["yes return", "haan wapas"])
def test_yes_return_does_not_book(text):
    chat = Chat()
    chat.say("tomorrow evening", text)
    assert chat.ship["timeline"] == [] and chat.state["awaiting"] == "confirm_rto"


def test_replies_fit_the_question():
    chat = Chat()
    assert "tell me the new day" in chat.say("tomorrow evening", "yes", "can I change it?")
    assert chat.say("saturday morning", "no") and "only help" not in Chat(F).say("No, I will pay cash")


def test_the_llm_alone_cannot_confirm_a_return():
    s = understand("take that thing away from my life", TODAY)
    merge(s, Meaning("refuse", "take that thing away"))
    assert s.maybe_refuse and not s.refuse
