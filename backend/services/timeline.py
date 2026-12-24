"""Turn stored events into lines a person can read."""
from datetime import datetime

from backend.services.metrics import REASONS
from backend.services.planning import IST

ACTIONS = {"reattempt": "New delivery booked", "address": "Address updated", "prepaid": "Switched to online payment",
           "rto": "Return to seller confirmed", "opt_out": "Messages turned off"}
SIGNALS = {"opt_out": "stop messages", "abuse": "anger", "discount": "wants a discount", "prepaid": "wants to pay online",
           "already_paid": "already paid", "refuse": "does not want it", "want": "wants delivery", "yes": "yes", "no": "no",
           "thanks": "thanks", "human": "wants a person", "info": "asks who we are", "address_ok": "address is fine"}


def clock(iso: str) -> str:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(IST).strftime("%-I:%M %p")


def short_date(iso: str) -> str:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(IST).strftime("%d %b")


def _rules_text(rules: dict) -> str:
    parts = [str(rules[k]) for k in ("day", "slot") if k in rules]
    parts += [k for k in ("pincode", "line1", "landmark") if k in rules]
    parts += [text for key, text in SIGNALS.items() if key in rules]
    return ", ".join(parts).replace("line1", "house and street") or "nothing clear"


def _line(kind: str, d: dict) -> tuple[str, str, str]:
    """(title, detail, colour)"""
    by = "" if d.get("by") in (None, "customer") else f" by {d['by']}"
    if kind == "delivery_failed":
        return "Delivery failed", f"{REASONS.get(d['reason'], d['reason'])}, attempt {d['attempt']}", "grey"
    if kind == "chat_started":
        return "Chat started", REASONS.get(d["reason"], d["reason"]), "blue"
    if kind == "understood":
        return "Customer replied", "Why the agent did what it did:", "blue"
    if kind == "confirmed":
        return "Customer said yes", "The agent may write to the TMS now", "green"
    if kind == "write_done":
        slot = f"{d['day']}, {d['slot']}" if "day" in d else "Checked in the TMS"
        return ACTIONS[d["action"]] + by, slot, "green"
    if kind == "write_waiting":
        return "TMS did not answer", f"{ACTIONS[d['action']]}: will retry, round {d['round']}", "amber"
    if kind == "write_rejected":
        return "TMS said no", f"{ACTIONS[d['action']]}: {d['code']}", "red"
    if kind == "handed_to_desk":
        return "Handed to the desk", d["why"], "red"
    if kind == "desk_action":
        return "Desk decision", f"{ACTIONS[d['action']]} requested by {d['by']}", "blue"
    simple = {"reminder_sent": ("Reminder sent", "No reply yet"), "taken_over": ("Taken over", "The agent is silent"),
              "given_back": ("Given back to the agent", ""), "desk_message": ("Desk replied", "")}
    title, detail = simple.get(kind, (kind, ""))
    return title + by, detail, "grey"


def readable(events: list[dict]) -> list[dict]:
    out = []
    for e in events:
        title, detail, colour = _line(e["kind"], e["detail"])
        why = None
        if e["kind"] == "understood":
            why = [("Rules", _rules_text(e["detail"]["rules"])),
                   ("LLM", (e["detail"]["llm"] or "not used").replace("_", " ")), ("Result", e["detail"]["note"])]
        at = e["detail"].get("at", e["at"])
        out.append({"title": title, "detail": detail, "colour": colour, "why": why, "time": clock(at), "date": short_date(at)})
    return out
