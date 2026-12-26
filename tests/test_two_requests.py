"""A customer may ask for anything, whatever the delivery failed for, and for two things at once."""
import pytest

from backend.services.llm import Meaning
from tests.helpers import Chat
from tests.test_web import Site


class Always:
    enabled = True

    def __init__(self, intent):
        self.intent = intent

    def classify(self, cid, masked, question):
        return Meaning(self.intent, masked)


PAYMENT = ["payment change karni hai", "payment mode change karna hai", "can you change my payment method", "cash on delivery change karni hai",
           "cash on delivery tha but mujhe online cash mein karwana hai", "COD ko online karwana hai", "भुगतान बदलना है", "பேமெண்ட் மாற்ற வேண்டும்"]


@pytest.mark.parametrize("text", PAYMENT)
@pytest.mark.parametrize("booked", [False, True])
@pytest.mark.parametrize("llm", [None, "wants_human", "already_paid", "off_topic", "refuse", "unclear"])
def test_payment_can_change_before_and_after_a_booking(text, booked, llm):
    chat = Chat()
    chat.say("tomorrow evening", *(["yes"] if booked else []))
    chat.agent.reader = Always(llm) if llm else None
    assert "399" in chat.say(text)
    chat.agent.reader = None
    chat.say("yes")
    assert sorted(chat.ship["timeline"]) == ["payment-mode", "reattempt"]


@pytest.mark.parametrize("text", ["address galat hai aur payment bhi change karni hai", "I also want to pay online and change the address",
                                  "address change karwana hai aur payment online"])
@pytest.mark.parametrize("reason", ["ADDRESS_ISSUE", "CUSTOMER_NOT_REACHABLE", "COD_NOT_READY", "FUTURE_DELIVERY_REQUESTED"])
def test_payment_and_address_in_one_message(text, reason):
    chat = Chat(reason)
    answer = chat.say(text)
    assert "399" in answer and "pincode" in answer
    chat.say("flat 9, MG Road, 560001", "tomorrow evening")
    assert chat.ship["timeline"] == []
    chat.say("yes")
    assert chat.ship["timeline"] == ["address", "payment-mode", "reattempt"]


@pytest.mark.parametrize("llm", [None, "wants_human", "refuse"])
def test_a_wrong_address_at_the_confirm_question_keeps_the_slot(llm):
    chat = Chat()
    chat.say("tomorrow evening")
    chat.agent.reader = Always(llm) if llm else None
    assert "pincode" in chat.say("mera address galat hai")
    chat.agent.reader = None
    answer = chat.say("flat 9, MG Road, 560001")
    assert "Friday 25 Dec" in answer
    chat.say("haan")
    assert chat.ship["timeline"] == ["address", "reattempt"]


@pytest.mark.parametrize("text", ["flat 9, MG Road, 560001 aur online pay karunga", "flat 9 MG Road 560001 and I will pay by UPI",
                                  "flat 9 MG Road aur online payment kar do, 560001"])
def test_payment_words_stay_out_of_the_address(text):
    chat = Chat("ADDRESS_ISSUE")
    chat.say(text, "yes")
    assert chat.ship["address"]["line1"].replace(",", "") == "flat 9 MG Road"
    assert chat.ship["timeline"] == ["address", "payment-mode"]


@pytest.mark.parametrize("line", ["Flat 4, Link Road", "12 Cash Counter Building, Station Road"])
def test_streets_with_money_words_are_kept(line):
    chat = Chat("ADDRESS_ISSUE")
    chat.say(f"{line}, 560001", "yes")
    assert chat.ship["address"]["line1"] == line


@pytest.mark.parametrize("text", ["payment change mat karo", "I will pay cash, change the time to morning", "address galat nahi hai", "cash hi dunga"])
def test_these_change_nothing_about_payment_or_address(text):
    chat = Chat()
    chat.say("tomorrow evening")
    chat.say(text)
    assert "prepaid" not in chat.state["plan"] and chat.state["awaiting"] != "address"


def test_an_angry_address_loop_still_reaches_the_desk():
    chat = Chat()
    chat.say(*["mera address galat hai"] * 4)
    assert chat.state["status"] == "ops"


# ---- demo chats when the sandbox cannot make a new order

def broken_sandbox(site, *awbs):
    for awb in awbs:
        site.fake.add(awb, "CUSTOMER_REFUSED", "en")
    site.creates = 0
    real = site.fake.route

    def route(req):
        if req.url.path == "/v1/sandbox/ndr":
            site.creates += 1
            return 500, {"error": {"code": "INTERNAL", "message": "Unexpected error"}}
        return real(req)
    site.fake.route = route
    return site


def open_demo(site, **data):
    return site.visitor().post("/demo-chat", data={"reason": "COD_NOT_READY", "language": "hi", **data})


def test_a_demo_reuses_only_our_own_orders():
    site = broken_sandbox(Site(), "DLV1", "DLVS1", "DLVS2", "DLVS3")
    site.fake.ships["DLVS3"]["opted_out"] = True
    used = []
    for _ in range(4):
        page = open_demo(site)
        assert page.status_code == 200 and "Type a message" in page.text
        used.append(site.store.query("SELECT awb FROM conversations ORDER BY rowid DESC LIMIT 1")[0]["awb"])
    assert set(used) == {"DLVS1", "DLVS2"} and used[0] != used[1]
    assert site.creates <= 6                                    # it stops asking the broken sandbox for a while


def test_a_reused_order_still_follows_the_visitors_choices():
    site = broken_sandbox(Site(), "DLVS1")
    open_demo(site)
    st = site.store.conversation(site.store.shipment("DLVS1")["conversation_id"])["state"]
    assert (st["reason"], st["lang"], st["awaiting"]) == ("COD_NOT_READY", "hi", "prepaid")


def test_without_any_order_the_visitor_gets_a_clear_error():
    assert open_demo(broken_sandbox(Site(), "DLV1")).status_code == 503


def test_a_busy_tms_is_not_taken_for_a_broken_one():
    site = Site()
    site.fake.add("DLVS1", "CUSTOMER_REFUSED", "en")
    site.fake.limit = 0
    assert open_demo(site).status_code == 503
    site.fake.limit = 30
    site.clock.sleep(61)
    assert open_demo(site).status_code == 200 and site.store.shipment("DLVS1") is None


def test_a_working_sandbox_makes_a_new_order():
    site = Site()
    site.fake.add("DLVS1", "CUSTOMER_REFUSED", "en")
    open_demo(site)
    assert site.store.shipment("DLVS1") is None
