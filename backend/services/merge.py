"""Combine the two readers. Rules own dates, slots and addresses; the LLM helps with intent."""
import re

from backend.services.language.parser import Signals
from backend.services.llm import Meaning

MESSAGING_WORD = re.compile(r"stop|messag|msg|sms|text|whatsapp|मैसेज|संदेश|மெசேஜ்|செய்தி")
FLAG = {"pay_online": "prepaid", "already_paid": "already_paid", "wants_human": "human",
        "asks_info": "info", "discount": "discount"}


def merge(s: Signals, meaning: Meaning | None) -> str:
    """Update the signals in place and return a short note for the timeline."""
    if meaning is None:
        return "rules only"
    intent = meaning.intent
    sure_delivery = bool(s.day and s.slot)

    if intent == "opt_out":
        if MESSAGING_WORD.search(meaning.evidence):
            s.opt_out = True
        elif not sure_delivery:
            s.abuse = True
        return "LLM: wants no more messages"
    if (s.refuse and intent == "deliver") or (intent == "refuse" and (s.day or s.prepaid)):
        s.conflict = True
        return "readers disagree: deliver or return?"
    if sure_delivery or s.refuse or s.prepaid:
        return "rules were sure"
    if intent == "off_topic":
        s.day, s.want = None, False
    elif intent == "deliver":
        s.want, s.abuse = True, False
    elif intent == "refuse":
        s.refuse = s.unsure = True                        # enough to ask about a return, not enough to confirm one
    elif intent == "abuse":
        s.abuse = not (s.want or s.day)
    elif intent in FLAG:
        setattr(s, FLAG[intent], True)
    return f"LLM: {intent}"
