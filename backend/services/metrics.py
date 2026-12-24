"""Numbers for the metrics page. "Rescued" means a re-attempt is booked, not yet delivered."""
import json
from datetime import datetime, timedelta
from math import pi
from statistics import median

from backend.services.planning import IST

REASONS = {"CUSTOMER_NOT_REACHABLE": "Not reachable", "FUTURE_DELIVERY_REQUESTED": "Later delivery",
           "ADDRESS_ISSUE": "Address issue", "COD_NOT_READY": "Cash not ready", "CUSTOMER_REFUSED": "Refused"}
LANGUAGES = {"en": "English", "hinglish": "Hinglish", "hi": "Hindi", "ta": "Tamil"}
OUTCOMES = [("rescued", "Rescued: new delivery booked", "c1"), ("talking", "Still talking", "c2"),
            ("desk", "Waiting for a person", "c3"), ("updated", "Address or payment fixed, no slot yet", "c4"),
            ("returned", "Returned to seller", "c5"), ("stopped", "Asked us to stop, or closed", "c6")]


def _minutes(start: str, end: str) -> float:
    return (datetime.fromisoformat(end) - datetime.fromisoformat(start.replace("Z", "+00:00"))).total_seconds() / 60


def _outcome(row: dict) -> str:
    if row["booked_at"]:
        return "rescued"
    return {"open": "talking", "ops": "desk", "resolved": "updated", "returned": "returned"}.get(row["status"], "stopped")


def _rates(rows: list[dict], key: str, names: dict) -> list[dict]:
    out = []
    for value, name in names.items():
        group = [r for r in rows if r[key] == value]
        if group:
            done = sum(1 for r in group if r["booked_at"])
            out.append({"name": name, "done": done, "all": len(group), "percent": round(100 * done / len(group))})
    return sorted(out, key=lambda x: -x["percent"])


def build(store, settings, include_demo: bool, now: datetime) -> dict:
    sources = ("live", "demo") if include_demo else ("live", "live")
    first_day = now.date() - timedelta(days=6)
    since = datetime.combine(first_day, datetime.min.time(), IST).astimezone().isoformat()
    rows = store.query(
        "SELECT c.id, c.status, c.state, c.first_message_at, c.resolved_at, c.booked_at, s.reason, s.attempted_at "
        "FROM conversations c JOIN shipments s ON s.awb=c.awb "
        "WHERE c.source IN (?,?) AND c.first_message_at IS NOT NULL "
        "AND julianday(c.first_message_at) >= julianday(?)", *sources, since)
    for r in rows:
        r["lang"] = json.loads(r.pop("state"))["lang"]
    contacted, rescued = len(rows), sum(1 for r in rows if r["booked_at"])
    solved = [_minutes(r["first_message_at"], r["resolved_at"]) for r in rows if r["resolved_at"]]
    quick = sum(1 for r in rows if _minutes(r["attempted_at"], r["first_message_at"]) <= 30)

    counts = {key: 0 for key, _, _ in OUTCOMES}
    for r in rows:
        counts[_outcome(r)] += 1
    circle, start, outcomes = 2 * pi * 70, 0.0, []
    for key, name, colour in OUTCOMES:
        length = circle * counts[key] / contacted if contacted else 0
        outcomes.append({"name": name, "count": counts[key], "colour": colour, "dash": f"{max(length - 2, 0):.1f} {circle:.1f}",
                         "offset": f"{-start:.1f}"})
        start += length

    days = []
    for i in range(7):
        day = first_day + timedelta(days=i)
        done = sum(1 for r in rows if r["booked_at"] and datetime.fromisoformat(r["booked_at"]).astimezone(IST).date() == day)
        days.append({"name": "Today" if i == 6 else f"{day:%a %d}", "count": done})
    most = max([d["count"] for d in days] + [1])
    for d in days:
        d["percent"] = round(100 * d["count"] / most)

    ids = {r["id"] for r in rows}
    usage = [u for u in store.query("SELECT conversation_id, input_tokens, output_tokens FROM llm_usage") if u["conversation_id"] in ids]
    dollars = (sum(u["input_tokens"] for u in usage) * settings.llm_input_price
               + sum(u["output_tokens"] for u in usage) * settings.llm_output_price) / 1e6
    return {
        "contacted": contacted, "resolved": len(solved), "rescued": rescued,
        "rescued_percent": round(100 * rescued / contacted) if contacted else 0,
        "people": int(10 * rescued / contacted + 0.5) if contacted else 0,
        "median_minutes": round(median(solved)) if solved else None,
        "quick_percent": round(100 * quick / contacted) if contacted else None,
        "cost": dollars * settings.usd_to_inr / rescued if rescued else None,
        "saved_low": rescued * 150, "saved_high": rescued * 200,
        "outcomes": outcomes, "days": days,
        "reasons": _rates(rows, "reason", REASONS), "languages": _rates(rows, "lang", LANGUAGES)}
