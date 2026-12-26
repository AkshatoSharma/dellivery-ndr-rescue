"""Dates we may book, and how a plan is shown to the customer."""
import re
from datetime import date, datetime, timedelta, timezone

from backend.services.language.replies import SLOTS, day_name, say

IST = timezone(timedelta(hours=5, minutes=30))
MAX_DAYS_AHEAD = 3
SLOT_ENDS = {"morning": 12, "afternoon": 16, "evening": 20}
PIN_CITY = {"400": "Mumbai", "110": "Delhi", "560": "Bengaluru", "411": "Pune", "500": "Hyderabad", "600": "Chennai",
            "641": "Coimbatore", "226": "Lucknow", "800": "Patna", "302": "Jaipur", "122": "Gurugram", "121": "Faridabad",
            "380": "Ahmedabad", "390": "Vadodara", "395": "Surat", "360": "Rajkot", "700": "Kolkata", "711": "Howrah", "682": "Kochi",
            "695": "Thiruvananthapuram", "673": "Kozhikode", "440": "Nagpur", "422": "Nashik", "452": "Indore", "462": "Bhopal", "492": "Raipur",
            "530": "Visakhapatnam", "520": "Vijayawada", "160": "Chandigarh", "141": "Ludhiana", "143": "Amritsar", "208": "Kanpur", "282": "Agra",
            "221": "Varanasi", "211": "Prayagraj", "248": "Dehradun", "834": "Ranchi", "781": "Guwahati", "751": "Bhubaneswar", "625": "Madurai",
            "620": "Tiruchirappalli", "570": "Mysuru", "575": "Mangaluru", "342": "Jodhpur", "313": "Udaipur"}
QUESTIONS = {"address": "ask_address", "city": "ask_city", "pincode": "ask_pincode", "prepaid": "ask_prepaid",
             "choice": "ask_choice", "confirm_rto": "confirm_rto"}


def ist_now() -> datetime:
    return datetime.now(IST)


def fit_date(day: date, slot: str, now: datetime) -> tuple[date, str | None]:
    """The nearest date we may book, and the rule that moved it (None if nothing changed)."""
    today, note = now.date(), None
    last = today + timedelta(days=MAX_DAYS_AHEAD)
    if day > last:
        day, note = last, "note_far"
    if day < today:
        day, note = today, "note_past"
    if day == today and now.hour >= SLOT_ENDS[slot]:
        day, note = today + timedelta(days=1), "note_past"
    if day.weekday() == 6:
        note = note or "note_sunday"
        day += timedelta(days=1 if day < last else -1)
    return day, note


def plan_actions(plan: dict) -> list[str]:
    """TMS writes this plan needs, in the order they must happen."""
    needs = {"address": "address" in plan, "prepaid": "prepaid" in plan,
             "reattempt": "day" in plan and "slot" in plan, "rto": "rto" in plan, "opt_out": "opt_out" in plan}
    return [action for action, needed in needs.items() if needed]


def hide_house_number(line: str) -> str:
    return re.sub(r"\d(?=\d)|(?<=\d)\d", "*", line) if re.search(r"\d", line) else line[:3] + "***"


def show_day(plan: dict, lang: str) -> str:
    return day_name(date.fromisoformat(plan["day"]), lang)


def _show_address(a: dict, lang: str) -> str:
    line = hide_house_number(a["line1"]) if a.get("on_file") else a["line1"]
    return say("plan_address", lang, address=", ".join(x for x in (line, a.get("landmark"), a["city"], a["pincode"]) if x))


def _show_extras(st: dict, lang: str) -> list[str]:
    """Payment and slot, as the customer will read them."""
    plan, parts = st["plan"], []
    if "prepaid" in plan:
        parts.append(say("plan_prepaid", lang, amount=st["facts"]["amount"]))
    if "day" in plan and "slot" in plan:
        parts.append(say("plan_slot", lang, day=show_day(plan, lang), slot=SLOTS[lang][plan["slot"]]))
    return parts


def ask_address(st: dict, lang: str) -> str:
    """Ask for the address, and first repeat what else we understood, so the customer knows we heard it."""
    parts = _show_extras(st, lang)
    return (say("noted", lang, plan="; ".join(parts)) + " " if parts else "") + say("ask_address", lang)


def question(st: dict, lang: str) -> str:
    """The question we are waiting on, so an off-topic message can be steered back to it."""
    plan, waiting = st["plan"], st["awaiting"]
    if waiting == "confirm":
        parts = [] if "address" not in plan else [_show_address(plan["address"], lang)]
        text = say("confirm", lang, plan="; ".join(parts + _show_extras(st, lang)))
        if "address" in plan and "landmark" not in plan["address"]:
            text += " " + say("landmark_hint", lang)
        return text
    if waiting == "when" and "day" in plan and "slot" not in plan:
        return say("ask_slot", lang, day=show_day(plan, lang))
    if waiting == "when" and "slot" in plan and "day" not in plan:
        return say("ask_day", lang, slot=SLOTS[lang][plan["slot"]])
    if st["booked"] and waiting in (None, "when"):
        return say("already_booked", lang, day=show_day(st["booked"], lang), slot=SLOTS[lang][st["booked"]["slot"]])
    return say(QUESTIONS.get(waiting, "ask_when"), lang)


def quick_replies(st: dict, now: datetime) -> list[str]:
    """Buttons for the web chat. Each one is plain text that the agent understands like typing."""
    lang, plan, waiting = st["lang"], st["plan"], st["awaiting"]
    if st["status"] not in ("open", "resolved") or waiting in (None, "address", "city", "pincode", "writing"):
        return []
    if waiting == "confirm":
        return [say("button_yes", lang), say("button_change", lang)]
    if waiting == "confirm_rto":
        return [say("button_yes", lang), say("button_deliver", lang)]
    if waiting == "choice":
        return [say("button_deliver", lang), say("button_return", lang)]
    if waiting == "prepaid":
        return [say("button_online", lang), say("button_cash", lang)]
    if "day" in plan:
        return list(SLOTS[lang].values())
    first, _ = fit_date(now.date() + timedelta(days=1), "evening", now)
    second, _ = fit_date(first + timedelta(days=1), "evening", now)
    options = [(first, "morning"), (first, "evening")] + ([(second, "evening")] if second > first else [])
    return [f"{day_name(d, lang)}, {SLOTS[lang][slot]}" for d, slot in options]
