"""Keep personal data away from the LLM: private messages are never sent, and the rest is masked."""
import re

from backend.services.language.vocabulary import ADDRESS_CUE, ADDRESS_WORD, CITIES, clean, rx

EMAIL = re.compile(r"\S+@\S+")
HAS_DIGIT = re.compile(r"\S*\d\S*")
PLACE_NAME = rx(
    *(c.lower() for c in CITIES), "(?:live|living|stay|staying|located) (?:in|at|near)", "[a-z]+(?:nagar|puram|ganj|abad|pally|wadi|halli)",
    "villa", "heights", "residency", "enclave", "vihar", "kunj", "marg", "bagh", "chowk", "park", "east", "west", "extension", "layout", "mandir",
    "masjid", "temple", "church", "hospital", "school", "college", "mall", "station", "नगर", "मार्ग", "विहार", "चौक", "मंदिर", "अस्पताल", "स्कूल",
    "மருத்துவமனை", "கோயில்", "கோவில்", "பள்ளி", f"[\u0b80-\u0bff]* ?நக(?:ர்|ரில்)")
PERSON = rx(
    "my name", "name is", "naam", "नाम", "பெயர்", "பேர்", "mr", "mrs", "ms", "shri", "speaking", "ji (?:ka|ke|ki|ko)", "जी (?:का|के|की|को)",
    "(?:give|hand)(?: it)?(?: over)? to", "will (?:take|collect|receive)", "ko de~", "को दे~", "கிட்ட", "வீட்டில் கொடு")
SECRET = rx(
    "password", "passcode", "cvv", "pin", "otp", "pan", "aadha+r", "ifsc", "account (?:no|num|number)", "passport", "licen[cs]e", "gmail", "yahoo",
    "hotmail", "outlook", "dot com", "at the rate", "पासवर्ड", "ओटीपी", "आधार", "पिन", "खाता", "பாஸ்வேர்ட்", "கணக்கு எண்")
_DIGIT_WORD = (r"(?:zero|oh|one|two|three|four|five|six|seven|eight|nine|double|triple|shunya|ek|do|teen|cha+r|pa+nch|che|chhe|saat|aath|nau|"
               r"शून्य|एक|दो|तीन|चार|पांच|पाँच|छह|छः|सात|आठ|नौ|ஒன்று|இரண்டு|மூன்று|நான்கு|ஐந்து|ஆறு|ஏழு|எட்டு|ஒன்பது|பூஜ்யம்)")
SPOKEN_NUMBER = re.compile(rf"(?<!\S){_DIGIT_WORD}(?:[ ,-]+{_DIGIT_WORD}){{3,}}(?!\S)")
NAME_LIKE = re.compile(r"(?<![.!?\n] )(?<!^)\b[A-Z][a-z]{2,}\b")                # a capital letter inside a sentence
NOT_A_NAME = set("""monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october
    november december jan feb mar apr jun jul aug sep oct nov dec google paytm phonepe gpay amazon flipkart meesho myntra whatsapp upi hindi english
    tamil india diwali christmas sir madam cash card dellivery please yes thanks stop""".split())


def is_private(text: str, known: tuple = ()) -> bool:
    """True if the message may hold an address, a name or a secret. The rules handle it alone."""
    low = clean(text)
    allowed = NOT_A_NAME | {word for name in known for word in name.lower().split()}
    return bool(ADDRESS_CUE.search(low) or ADDRESS_WORD.search(low) or PLACE_NAME.search(low) or PERSON.search(low) or SECRET.search(low)
                or SPOKEN_NUMBER.search(low) or any(word.lower() not in allowed for word in NAME_LIKE.findall(text)))


def mask(text: str, first_name: str = "") -> str:
    """The LLM only names the intent, so it needs no number at all: the rules read dates and times."""
    text = HAS_DIGIT.sub("[number]", EMAIL.sub("[email]", clean(text)))
    if len(first_name) > 1:
        text = re.sub(re.escape(first_name.lower()), "[name]", text)
    return text
