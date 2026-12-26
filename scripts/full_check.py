"""One command that checks the whole running app: pages, logins, chat, desk, STOP and test hooks.

    python -m scripts.full_check                                  starts a private copy with a fake TMS, touches nothing real
    APP_URL=https://your-app python -m scripts.full_check         checks a deployed app (makes 3 test orders in the sandbox)
"""
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx

from backend.config import Settings
from backend.services.planning import fit_date, ist_now
from scripts.play import start_private_app

LIVE = os.environ.get("APP_URL", "").rstrip("/")
PORT = 8078
APP, results = LIVE or f"http://127.0.0.1:{PORT}", []


class TMSDown(Exception):
    pass


def make_order(client: httpx.Client, path: str, reason: str, language: str) -> httpx.Response:
    for wait in (0, 45, 45):                 # a full TMS minute clears in this time
        time.sleep(wait)
        page = client.post(path, data={"reason": reason, "language": language})
        if page.status_code != 503:
            return page
    raise TMSDown


def check(title: str, ok, detail: str = "") -> None:
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", title, "" if ok else f"-> {detail[:200]}", flush=True)


def browser(role: str = "") -> httpx.Client:
    client = httpx.Client(base_url=APP, headers={"origin": APP}, follow_redirects=True, timeout=200)
    if role:
        client.post(f"/demo-login/{role}")
    return client


class Customer:
    def __init__(self, language: str = "en", reason: str = "CUSTOMER_NOT_REACHABLE"):
        self.http = browser()
        self.url, self.last = str(make_order(self.http, "/demo-chat", reason, language).url), 0
        self.greeting = self.read()

    def _new(self, data: dict) -> str:
        self.data = data
        fresh = [m for m in data["messages"] if m["id"] > self.last]
        self.last = max([self.last] + [m["id"] for m in fresh])
        return " ".join(m["text"] for m in fresh if m["sender"] != "customer")

    def read(self) -> str:
        return self._new(self.http.get(f"{self.url}/messages").json())

    def say(self, text: str) -> str:
        return self._new(self.http.post(f"{self.url}/messages", data={"text": text, "after": self.last}).json())


def pages_and_security() -> None:
    guest, desk, admin = browser(), browser("desk"), browser("admin")
    started = time.monotonic()
    check("server answers /health", guest.get("/health").json() == {"ok": True})
    check("it answers within 3 seconds", time.monotonic() - started < 3)
    home = guest.get("/")
    check("login page opens", home.status_code == 200 and "Chat as a customer" in home.text)
    files = ("app.css", "chat.js", "inbox.js", "theme.js", "favicon.svg")
    check("styles and scripts load", all(guest.get(f"/static/{f}").status_code == 200 for f in files))
    check("security headers are set", "frame-ancestors 'none'" in home.headers.get("content-security-policy", ""))
    check("without a login the inbox is closed", guest.get("/inbox").url.path == "/")
    check("a wrong password is refused", guest.post("/login", data={"username": "desk", "password": "wrong"}).status_code == 401)
    outside = httpx.post(f"{APP}/demo-login/admin", headers={"origin": "https://other.example"}, timeout=60)
    check("a form from another website is refused", outside.status_code == 403)
    for path in ("/inbox", "/shipments"):
        check(f"desk opens {path}", desk.get(path).status_code == 200)
    check("desk cannot open /metrics or /brands", all(desk.get(p).status_code == 403 for p in ("/metrics", "/brands")))
    for path in ("/inbox", "/shipments", "/metrics", "/brands"):
        check(f"admin opens {path}", admin.get(path).status_code == 200)
    with ThreadPoolExecutor(20) as pool:
        codes = list(pool.map(lambda _: httpx.get(f"{APP}/health", timeout=60).status_code, range(60)))
    check("60 requests at once all work", codes == [200] * 60, str(codes))


def customer_books() -> None:
    chat = Customer()
    check("customer chat opens with a greeting", "Dellivery" in chat.greeting, chat.greeting)
    check("quick reply buttons are shown", chat.data["buttons"])
    answer = chat.say("what is the cricket score?")
    check("cricket question brings the customer back to the delivery", "delivery" in answer, answer)
    answer = chat.say("tomorrow evening")
    check("bot asks before booking", "?" in answer and "Done" not in answer, answer)
    answer = chat.say("yes")
    check("a yes books the slot", "Done" in answer, answer)
    stranger = httpx.get(chat.url, timeout=60)
    check("a stranger with the link must give the phone digits", "Last 4 digits" in stranger.text)
    check("a stranger cannot read the messages", httpx.get(f"{chat.url}/messages", timeout=60).status_code == 403)


def customer_wants_two_things() -> None:
    chat = Customer(reason="ADDRESS_ISSUE")
    answer = chat.say("I also want to pay online and change the address")
    check("bot hears payment and address in one message", "online payment" in answer and "pincode" in answer, answer)


def customer_stops() -> None:
    chat = Customer()
    answer = chat.say("STOP")
    check("STOP is accepted", answer and chat.data["closed"], answer)
    check("no message is sent after STOP", chat.say("hello") == "")


def desk_works(key: str) -> None:
    desk = browser("desk")
    page = make_order(desk, "/test-ndr", "CUSTOMER_NOT_REACHABLE", "en")
    awb = page.url.path.split("/")[-1]
    check("desk sees the chat in the inbox", awb and "Dellivery" in page.text)
    desk.post(f"/inbox/{awb}/take-over")
    page = desk.post(f"/inbox/{awb}/say", data={"text": "Hello from the desk"})
    check("desk takes over and writes to the customer", "Hello from the desk" in page.text)
    started = httpx.post(f"{APP}/api/eval/conversations", json={"awb": awb, "tms_api_key": key}, timeout=200)
    check("test hook starts a chat without a login", started.status_code == 200, started.text)
    if started.status_code == 200:
        url = f"{APP}/api/eval/conversations/{started.json()['conversation_id']}/messages"
        answer = httpx.post(url, json={"text": "tomorrow morning"}, timeout=200).json()
        check("test hook answers in the agreed format", list(answer) == ["messages"] and set(answer["messages"][0]) == {"text"}, str(answer))
        check("test hook did not replace the desk's chat", "Hello from the desk" in desk.get(f"/inbox/{awb}").text)
    day, _ = fit_date(ist_now().date() + timedelta(days=1), "evening", ist_now())
    page = desk.post(f"/inbox/{awb}/book", data={"day": str(day), "slot": "evening"})
    check("desk books a slot", "Booked" in page.text and "error=" not in str(page.url), str(page.url))


def languages() -> None:
    for name, letters, turns in (("hi", "[\u0900-\u097f]", ("कल शाम", "हाँ")), ("ta", "[\u0b80-\u0bff]", ("நாளை மாலை", "ஆம்"))):
        chat = Customer(name)
        first, last = chat.say(turns[0]), chat.say(turns[1])
        check(f"language {name}: greeting, question and booking", all(re.search(letters, x) for x in (chat.greeting, first, last))
              and not chat.data["closed"], last)


def main() -> int:
    print(f"Checking {APP}" + ("" if LIVE else " (a private copy with a fake TMS). Takes 1 to 3 minutes."), flush=True)
    app = None if LIVE else start_private_app(PORT, LLM_PROVIDER="none")
    parts = [pages_and_security, customer_books, customer_stops,
             lambda: desk_works(Settings.from_env().tms_api_key if LIVE else "local-check")] + ([] if LIVE else [customer_wants_two_things, languages])
    skipped = 0
    try:
        for part in parts:
            try:
                part()
            except TMSDown:
                skipped += 1
                print("SKIP this part: the TMS is not creating test orders right now")
            except Exception as e:
                check(f"part {getattr(part, '__name__', 'desk')}", False, f"{type(e).__name__}: {e}")
    finally:
        if app:
            app.terminate()
    print(f"\n{sum(results)}/{len(results)} passed" + (f", {skipped} parts skipped" if skipped else ""))
    return int(not all(results))


if __name__ == "__main__":
    sys.exit(main())
