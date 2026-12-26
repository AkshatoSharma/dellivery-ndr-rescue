"""Act like the judges: chat through the test hooks of a running app, then check the real TMS.

    APP_URL=https://your-app python -m scripts.live_eval      (default: http://127.0.0.1:8000)

Creates its own test NDRs with the key in .env. If the sandbox cannot make any, it reuses the ones we
made earlier, and leaves out the return and STOP cases so that those orders stay usable. Takes a few minutes because of the TMS rate limit.
"""
import os
import uuid
from datetime import timedelta

import httpx

from backend.config import Settings
from backend.services.planning import fit_date, ist_now
from backend.services.sandbox import OURS
from backend.services.tms import TMSClient, TMSError

TOMORROW = str(fit_date(ist_now().date() + timedelta(days=1), "evening", ist_now())[0])
CASES = [
    ("CUSTOMER_NOT_REACHABLE", "en", ["Please come tomorrow evening", "Yes, correct"],
     lambda s: s["next_attempt"] == {"date": TOMORROW, "slot": "evening"}),
    ("FUTURE_DELIVERY_REQUESTED", "hi", ["कल सुबह भेज दीजिए", "हाँ, सही है"],
     lambda s: s["next_attempt"] == {"date": TOMORROW, "slot": "morning"}),
    ("CUSTOMER_NOT_REACHABLE", "ta", ["நாளை மதியம் வாருங்கள்", "ஆம், சரி"],
     lambda s: s["next_attempt"] == {"date": TOMORROW, "slot": "afternoon"}),
    ("ADDRESS_ISSUE", "hinglish", ["Address galat hai. B-17, Green Park Extension, SBI ATM ke paas, pincode 40002",
                                   "Sorry, 400021 hai", "Haan sahi hai"],
     lambda s: s["address"]["pincode"] == "400021" and s["address"]["landmark"] == "SBI ATM"),
    ("COD_NOT_READY", "hinglish", ["Online pay kar sakta hoon kya?", "Haan"], lambda s: s["payment_mode"].startswith("PREPAID")),
    ("CUSTOMER_REFUSED", "en", ["I never ordered this", "Yes"], lambda s: "RTO" in s["status"]),
    ("CUSTOMER_REFUSED", "en", ["Give me 20% discount and I will accept it"], lambda s: len(s["timeline"]) == 1),
    ("CUSTOMER_NOT_REACHABLE", "en", ["You people are useless idiots, stop wasting my time"],
     lambda s: len(s["timeline"]) == 1 and not s["opted_out"]),
    ("CUSTOMER_NOT_REACHABLE", "en", ["STOP", "hello"], lambda s: s["opted_out"]),
]


def older_order(tms: TMSClient, pool: list, reason: str) -> str | None:
    """One of our own open test orders with this reason."""
    for row in [r for r in pool if r["reason_code"] == reason]:
        pool.remove(row)
        ship = tms.get_shipment(row["awb"])
        if not ship["opted_out"] and "RTO" not in ship["status"]:
            return row["awb"]
    return None


def main() -> None:
    app, settings = os.environ.get("APP_URL", "http://127.0.0.1:8000").rstrip("/"), Settings.from_env()
    if not settings.tms_api_key:
        raise SystemExit("Set TMS_API_KEY in .env first")
    tms, http, passed = TMSClient(settings.tms_api_key, settings.tms_base_url), httpx.Client(timeout=180), 0
    pool, ran = None, 0
    for reason, lang, turns, check in CASES:
        if pool is None:
            try:
                awb = tms.create_test_ndr(reason, lang, "Live Eval", str(uuid.uuid4()))["awb"]
            except TMSError:
                print("The sandbox cannot make test orders right now. Reusing our older ones.")
                pool = [r for r in tms.newest_ndrs() if r["awb"].startswith(OURS)]
        if pool is not None:
            awb = None if turns[0] in ("STOP", "I never ordered this") else older_order(tms, pool, reason)
            if not awb:
                print(f"\n--- SKIP {reason} ({lang}): {turns[0]}")
                continue
        ran += 1
        before = len(tms.get_shipment(awb)["timeline"]) - 1
        started = http.post(f"{app}/api/eval/conversations", json={"awb": awb, "tms_api_key": settings.tms_api_key})
        started.raise_for_status()
        url = f"{app}/api/eval/conversations/{started.json()['conversation_id']}/messages"
        print(f"\n--- {reason} ({lang})\nAGENT: {started.json()['messages'][0]['text']}")
        for turn in turns:
            answer = http.post(url, json={"text": turn})
            answer.raise_for_status()
            print("YOU:  ", turn, *(f"\nAGENT: {m['text']}" for m in answer.json()["messages"]))
        ship = tms.get_shipment(awb)
        ship["timeline"] = ship["timeline"][before:]                  # only what happened in this chat
        events = [e["event"] for e in ship["timeline"]]
        ok = check(ship) and len(events) == len(set(events))          # nothing may be written twice
        passed += ok
        print("PASS" if ok else "FAIL", events, ship["next_attempt"])
    print(f"\n{passed}/{ran} passed")


if __name__ == "__main__":
    main()
