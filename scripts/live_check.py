"""Check the TMS client against the real sandbox: python -m scripts.live_check

Writes only to test NDRs that it creates itself.
"""
import uuid
from datetime import timedelta

from backend.config import Settings
from backend.services.planning import fit_date, ist_now
from backend.services.tms import TMSClient, TMSError

settings = Settings.from_env()
if not settings.tms_api_key:
    raise SystemExit("Set TMS_API_KEY in .env first")
tms, today = TMSClient(settings.tms_api_key, settings.tms_base_url), ist_now().date()
good = str(fit_date(today + timedelta(days=1), "evening", ist_now())[0])
results = []


def new() -> str:
    return tms.create_test_ndr("CUSTOMER_NOT_REACHABLE", "hi", "Live Check", str(uuid.uuid4()))["awb"]


def check(title: str, action, ok) -> None:
    try:
        out = action()
    except TMSError as e:
        out = e
    passed = bool(ok(out)) if not isinstance(out, Exception) or getattr(ok, "wants_error", False) else False
    results.append(passed)
    shown = {k: out.get(k) for k in ("status", "next_attempt", "address", "opted_out")} if isinstance(out, dict) else out
    print("PASS" if passed else "FAIL", title, "" if passed else f"-> {shown}")


def rejected(code: str):
    def ok(out) -> bool:
        return getattr(out, "code", None) == code
    ok.wants_error = True
    return ok


if __name__ == "__main__":
    a, b, c = new(), new(), new()
    slot = {"date": good, "slot": "evening"}
    check("new NDR is found on the last page", lambda: {n["awb"] for n in tms.newest_ndrs()}, lambda awbs: c in awbs)
    check("book a slot", lambda: tms.reattempt(a, good, "evening", "live-1"), lambda s: s["next_attempt"] == slot)
    check("book the same slot again", lambda: tms.reattempt(a, good, "evening", "live-2"),
          lambda s: sum(e["event"] == "REATTEMPT_SCHEDULED" for e in s["timeline"]) == 1)
    check("address without a landmark", lambda: tms.update_address(b, "12 Test Road", "", "Mumbai", "400021", "live-1"),
          lambda s: s["address"]["pincode"] == "400021")
    check("unserved pincode is refused", lambda: tms.update_address(b, "12 Test Road", "Park", "Mumbai", "999999", "live-2"),
          rejected("NOT_SERVICEABLE"))
    check("opt out", lambda: tms.opt_out(c, "live-1"), lambda s: s["opted_out"])
    check("no booking after opt out", lambda: tms.reattempt(c, good, "morning", "live-2"), rejected("OPTED_OUT"))
    print(f"{sum(results)}/{len(results)} passed")
