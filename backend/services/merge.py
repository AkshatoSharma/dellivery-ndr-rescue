"""Combine the two readers. The LLM can make us ask a question or call a person.
Only the rules, on the customer's own words, can book, return, stop messages or close a chat."""
from backend.services.language.parser import Signals
from backend.services.llm import Meaning

FLAG = {"pay_online": "prepaid", "already_paid": "already_paid", "wants_human": "human",
        "asks_info": "info", "discount": "discount"}


def merge(s: Signals, meaning: Meaning | None) -> str:
    """Update the signals in place and return a short note for the timeline."""
    if meaning is None:
        return "rules only"
    intent = meaning.intent
    sure_delivery = bool(s.day and s.slot)

    if (s.refuse and intent == "deliver") or (intent == "refuse" and s.day):
        s.conflict = True
        return "readers disagree: deliver or return?"
    if sure_delivery or s.refuse or s.prepaid or s.fix_address:
        return "rules were sure"
    if intent == "off_topic":
        s.day, s.want = None, False
    elif intent == "deliver":
        s.want, s.abuse = True, False
    elif intent == "refuse":
        s.maybe_refuse = True
    elif intent == "opt_out":
        s.maybe_stop = True
    elif intent in FLAG:
        setattr(s, FLAG[intent], True)
    return f"LLM: {intent}"
