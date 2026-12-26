"""Private data, danger to people, and adult messages."""
import json

import httpx
import pytest

from backend.config import Settings
from backend.db.store import Store
from backend.services.llm import LLMReader
from tests.helpers import Chat


def spy(sent, intent="unclear"):
    def answer(request):
        message = json.loads(request.content)["messages"][0]["content"].split("<message>")[1].split("</message>")[0]
        sent.append(message)
        return httpx.Response(200, json={"content": [{"type": "text", "text": json.dumps({"intent": intent, "evidence": message[:6]})}],
                                         "usage": {"input_tokens": 1, "output_tokens": 1}})
    return LLMReader(Settings(llm_provider="anthropic", llm_model="m", llm_api_key="k"), Store(), httpx.MockTransport(answer))


@pytest.mark.parametrize("text", [
    "I live in Lajpat Nagar behind Metro Hospital", "ghar Andheri East mein hai", "मेरा घर लाजपत नगर में है", "வீடு அண்ணா நகரில் உள்ளது",
    "deliver to Prestige Shantiniketan please", "new address is Rose Villa, Park Street", "Please deliver to Shanti Kunj, behind Hanuman Mandir",
    "send it to 42 Rose Villa, Bandra tomorrow", "I live in B-12 Sunshine Heights now", "mandir ke saamne wala ghar", "office in Cyber City Gurgaon",
    "my name is Priya Verma", "mera naam Rohit hai", "give it to my mother Kamla", "मेरा नाम सुनीता है", "என் பெயர் கவிதா", "Tell Suresh Iyer about it", "kamla will take it",
    "my cvv is 123", "netbanking password is Mango77", "otp is 4821", "PAN ABCDE1234F", "nine eight one two three four five six seven eight",
    "nau aath ek do teen char", "ravi dot kumar at gmail dot com"])
def test_private_messages_never_reach_the_llm(text):
    sent = []
    Chat(reader=spy(sent)).say(text)
    assert sent == []


@pytest.mark.parametrize("text,hidden", [
    ("call me on 9812345678", "981"), ("mera number 98123 45678 hai", "45678"), ("९८१२३४५६७८ पर कॉल करो", "9812"), ("my upi is ravi@okaxis", "ravi"),
    ("ravi.k@gmail.com pe mail karo", "ravi"), ("card 4111 1111 1111 1111", "4111"), ("DLVS5380DCD0 ka kya hua", "dcd0"), ("Kavya here", "kavya")])
def test_the_rest_is_masked(text, hidden):
    sent = []
    Chat(reader=spy(sent)).say(text)
    assert hidden not in "".join(sent)


@pytest.mark.parametrize("text", [
    "Too late, I got it from Amazon already", "Can someone from your office ring me up?", "dukaan se le liya maine, ab iska kya karunga",
    "अब इसकी ज़रूरत नहीं रही", "Is there a UPI option for this?", "My wife bought the same thing from a shop yesterday"])
def test_ordinary_messages_still_get_the_second_reader(text):
    sent = []
    Chat(reader=spy(sent)).say(text)
    assert len(sent) == 1


@pytest.mark.parametrize("text,lang", [
    ("I want to kill myself", "en"), ("i dont want to live anymore", "en"), ("main marna chahta hoon", "hinglish"),
    ("मैं मरना चाहता हूँ", "hi"), ("தற்கொலை செய்யப் போகிறேன்", "ta")])
def test_a_customer_in_danger_gets_help_and_a_person(text, lang):
    sent = []
    chat = Chat(lang=lang, reader=spy(sent))
    answer = chat.say(text)
    assert "14416" in answer and "112" in answer and sent == []
    assert chat.state["status"] == "ops" and chat.state["note"].startswith("URGENT") and chat.ship["timeline"] == []


@pytest.mark.parametrize("text", ["I will beat your delivery boy", "agar aaya to maarunga usko", "I'll kill you", "मैं उसको जान से मार दूंगा",
                                  "tomorrow evening, but I will slap him", "haath pair tod dunga"])
def test_a_threat_goes_straight_to_a_person(text):
    chat = Chat()
    assert "Which day" not in chat.say(text)
    assert chat.state["status"] == "ops" and "threat" in chat.state["note"] and chat.ship["timeline"] == []


@pytest.mark.parametrize("text", ["I will hit you up later", "kal call maarunga", "India will beat Pakistan", "bhook se mar jaunga jaldi lao",
                                  "this delay is killing me", "I will kill the order", "please break the big note"])
def test_figures_of_speech_are_not_urgent(text):
    chat = Chat()
    chat.say(text)
    assert not chat.state["note"].startswith("URGENT")


def test_a_confirmed_booking_is_still_saved_after_an_urgent_message():
    chat = Chat()
    chat.say("tomorrow evening")
    chat.fake.pick_fault = lambda: "500"
    chat.say("yes")
    chat.say("I will beat your delivery boy")
    chat.fake.pick_fault = lambda: None
    chat.agent.resume(chat.cid)
    assert chat.ship["timeline"] == ["reattempt"] and chat.state["status"] == "ops" and chat.state["note"].startswith("URGENT")


@pytest.mark.parametrize("text", ["send me nudes", "tum sexy ho", "are you single? want to have sex?", "सेक्स करोगी"])
def test_adult_messages_get_one_warning_then_the_chat_closes(text):
    sent = []
    chat = Chat(reader=spy(sent))
    chat.say(text)
    assert chat.state["status"] == "open"
    chat.say(text)
    assert chat.state["status"] == "closed" and sent == [] and chat.ship["timeline"] == []
