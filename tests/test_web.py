"""Pages, security and the test hooks, through real HTTP requests."""
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.services.auth import Throttle
from backend.services.planning import IST
from backend.services.worker import quiet_hours
from tests.fake_tms import Clock, FakeTMS
from tests.helpers import THU_10AM, fake_client

ORIGIN = {"origin": "http://testserver"}


class Site:
    def __init__(self, **settings):
        self.clock, self.now = Clock(), THU_10AM
        self.fake = FakeTMS(self.clock, ndrs=0)
        client = fake_client(self.fake, self.clock)
        self.app = create_app(Settings(db_path=":memory:", tms_api_key="own", eval_hooks=True, run_worker=False, **settings),
                              tms_for=lambda key: client, now=lambda: self.now)
        self.store, self.agent, self.worker = self.app.state.store, self.app.state.agent, self.app.state.worker

    def visitor(self, role=None):
        browser = TestClient(self.app, headers=ORIGIN)
        if role:
            assert browser.post(f"/demo-login/{role}").status_code == 200
        return browser

    def chat(self, reason="CUSTOMER_NOT_REACHABLE", lang="en", source="demo"):
        awb = f"W{len(self.fake.ndrs)}"
        self.fake.add(awb, reason, lang)
        cid, _ = self.agent.start("own", awb, source)
        return awb, cid, self.store.conversation(cid)["token"]


@pytest.fixture
def site():
    return Site()


def test_hooks_work_without_login_cookie_or_origin(site):
    site.fake.add("E1", "CUSTOMER_REFUSED")
    http = TestClient(site.app)
    r = http.post("/api/eval/conversations", json={"awb": "E1", "tms_api_key": "k"})
    assert r.status_code == 200 and set(r.json()) == {"conversation_id", "messages"} and set(r.json()["messages"][0]) == {"text"}
    url = f"/api/eval/conversations/{r.json()['conversation_id']}/messages"
    http.post(url, json={"text": "I never ordered this"})
    assert set(http.post(url, json={"text": "yes"}).json()) == {"messages"}
    assert site.fake.ships["E1"]["status"] == "RTO_CONFIRMED"


def test_hooks_report_unknown_ids(site):
    http = TestClient(site.app)
    assert http.post("/api/eval/conversations", json={"awb": "NOPE", "tms_api_key": "k"}).status_code == 404
    assert http.post("/api/eval/conversations/nope/messages", json={"text": "hi"}).status_code == 404
    _, cid, _ = site.chat()                                  # a real chat cannot be reached through the hooks
    assert http.post(f"/api/eval/conversations/{cid}/messages", json={"text": "hi"}).status_code == 404


def test_hooks_are_off_without_the_flag():
    app = create_app(Settings(db_path=":memory:", run_worker=False), tms_for=lambda key: None)
    assert TestClient(app).post("/api/eval/conversations", json={"awb": "E1", "tms_api_key": "k"}).status_code == 404


def test_brand_settings_never_change_the_hooks(site):
    site.store.save_brand("boAt", {"actions": [], "languages": ["en"]})
    site.fake.add("E1", "CUSTOMER_NOT_REACHABLE", "hi")
    cid, texts = site.agent.start("k", "E1", "eval")
    assert "नमस्ते" in texts[0]
    site.agent.reply(cid, "कल शाम")
    site.agent.reply(cid, "हाँ")
    assert site.fake.ships["E1"]["timeline"] == ["reattempt"]


@pytest.mark.parametrize("path", ["/inbox", "/shipments", "/metrics", "/brands"])
def test_pages_need_a_login_and_open_for_admin(site, path):
    site.chat()
    assert site.visitor().get(path, follow_redirects=False).headers["location"] == "/"
    assert site.visitor("admin").get(path).status_code == 200


def test_desk_cannot_open_admin_pages(site):
    desk = site.visitor("desk")
    assert desk.get("/metrics").status_code == 403 and desk.get("/brands").status_code == 403
    assert desk.post("/brands", data={"name": "boAt", "tone": "formal"}).status_code == 403


def test_password_login(site):
    http = site.visitor()
    assert http.post("/login", data={"username": "admin", "password": "wrong"}).status_code == 401
    http.post("/login", data={"username": "admin", "password": "demo-admin-2026"})
    assert http.get("/metrics").status_code == 200
    http.post("/logout")
    assert http.get("/inbox", follow_redirects=False).status_code == 303


def test_posts_from_another_website_are_refused(site):
    desk = site.visitor("desk")
    assert desk.post("/logout", headers={"origin": "https://evil.example"}).status_code == 403


def test_customer_link_needs_the_right_digits(site):
    _, cid, token = site.chat()
    http = site.visitor()
    assert "Last 4 digits" in http.get(f"/c/{token}").text
    assert http.get(f"/c/{token}/messages").status_code == 403
    for _ in range(5):
        assert "do not match" in http.post(f"/c/{token}/verify", data={"digits": "0000"}).text
    assert http.post(f"/c/{token}/verify", data={"digits": "4321"}).status_code == 429       # locked


def test_customer_chats_after_confirming_digits(site):
    awb, _, token = site.chat()
    http = site.visitor()
    http.post(f"/c/{token}/verify", data={"digits": "4321"})
    first = http.get(f"/c/{token}/messages").json()
    assert first["buttons"] and "9876504321" not in http.get(f"/c/{token}").text
    http.post(f"/c/{token}/messages", data={"text": first["buttons"][0]})
    done = http.post(f"/c/{token}/messages", data={"text": "Yes, correct"}).json()
    assert "booked" in done["messages"][-1]["text"] and site.fake.ships[awb]["timeline"] == ["reattempt"]


def test_one_customers_cookie_does_not_open_another_chat(site):
    _, _, mine = site.chat()
    _, _, other = site.chat()
    http = site.visitor()
    http.post(f"/c/{mine}/verify", data={"digits": "4321"})
    cookie = next(c.value for c in http.cookies.jar if c.name == "chat")
    thief = TestClient(site.app, headers={**ORIGIN, "cookie": f"chat={cookie}"})
    assert thief.get(f"/c/{mine}/messages").status_code == 200 and thief.get(f"/c/{other}/messages").status_code == 403


def test_old_links_expire(site):
    _, cid, token = site.chat()
    site.store.query("UPDATE conversations SET created_at='2026-01-01T00:00:00.000+00:00' WHERE id=?", cid)
    assert site.visitor().get(f"/c/{token}").status_code == 404


def test_takeover_silences_the_agent_until_given_back(site):
    awb, cid, _ = site.chat()
    desk = site.visitor("desk")
    desk.post(f"/inbox/{awb}/take-over")
    assert site.agent.reply(cid, "tomorrow evening") == []
    desk.post(f"/inbox/{awb}/say", data={"text": "Hello from the desk <b>"})
    assert "Hello from the desk &lt;b&gt;" in desk.get(f"/inbox/{awb}").text
    desk.post(f"/inbox/{awb}/give-back")
    assert "Friday 25 Dec" in site.agent.reply(cid, "tomorrow evening")[0]


def test_desk_books_through_the_same_safe_path(site):
    awb, _, _ = site.chat()
    desk = site.visitor("desk")
    site.fake.faults = [None, "lost"]
    desk.post(f"/inbox/{awb}/book", data={"day": "2026-12-26", "slot": "morning"})
    assert site.fake.ships[awb]["timeline"] == ["reattempt"] and site.store.shipment(awb)["status"] == "booked"
    assert "cannot be booked" in desk.post(f"/inbox/{awb}/book", data={"day": "2026-12-27", "slot": "morning"}).text


def test_return_needs_the_second_click(site):
    awb, _, _ = site.chat()
    desk = site.visitor("desk")
    desk.post(f"/inbox/{awb}/return")
    assert site.fake.ships[awb]["timeline"] == []
    desk.post(f"/inbox/{awb}/return", data={"sure": "yes"})
    assert site.fake.ships[awb]["timeline"] == ["rto"]


def test_nobody_can_message_after_stop(site):
    awb, cid, _ = site.chat()
    site.agent.reply(cid, "STOP")
    desk = site.visitor("desk")
    before = len(site.store.messages(cid))
    assert "said STOP" in desk.post(f"/inbox/{awb}/take-over").text
    desk.post(f"/inbox/{awb}/say", data={"text": "hello"})
    assert len(site.store.messages(cid)) == before


def test_shipment_filters(site):
    site.chat("ADDRESS_ISSUE", "ta")
    awb, _, _ = site.chat("COD_NOT_READY", "hi")
    desk = site.visitor("desk")
    text = desk.get("/shipments?reason=COD_NOT_READY&language=hi&status=talking").text
    assert awb in text and "1 failed deliveries" in text
    assert "No shipments match" in desk.get("/shipments?awb=zzz").text


def test_metrics_count_the_right_things(site):
    _, a, _ = site.chat()
    _, b, _ = site.chat("CUSTOMER_REFUSED")
    _, tests, _ = site.chat(source="eval")
    for cid, turns in ((a, ["tomorrow evening", "yes"]), (b, ["cancel it", "yes"]), (tests, ["tomorrow evening", "yes"])):
        for t in turns:
            site.agent.reply(cid, t)
    from backend.services.metrics import build
    m = build(site.store, site.app.state.settings, True, datetime.now(IST))
    assert (m["contacted"], m["resolved"], m["rescued"], m["rescued_percent"]) == (2, 2, 1, 50)
    assert build(site.store, site.app.state.settings, False, datetime.now(IST))["contacted"] == 0


def test_metrics_page_works_with_no_data(site):
    assert "No chats yet" in site.visitor("admin").get("/metrics").text


def test_demo_chat_skips_the_digits(site):
    page = site.visitor().post("/demo-chat", data={"reason": "COD_NOT_READY", "language": "ta"})
    assert page.status_code == 200 and "Type a message" in page.text


def test_worker_imports_contacts_and_reminds():
    site = Site(auto_contact=True)
    site.fake.add("L1", "CUSTOMER_NOT_REACHABLE", "en")
    site.now = datetime(2026, 12, 24, 10, 0, tzinfo=IST)     # the fake NDR failed at 09:30
    site.worker.poll()
    site.worker.poll()
    site.worker.contact()
    cid = site.store.shipment("L1")["conversation_id"]
    assert len(site.store.messages(cid)) == 1
    site.store.query("UPDATE conversations SET last_out_at='2026-12-24T04:30:00.000+00:00'")
    site.now += timedelta(minutes=50)
    site.worker.remind()
    assert len(site.store.messages(cid)) == 2
    site.store.query("UPDATE conversations SET last_out_at='2026-12-24T05:20:00.000+00:00'")
    site.now += timedelta(minutes=50)
    site.worker.remind()
    assert len(site.store.messages(cid)) == 2 and site.store.shipment("L1")["status"] == "needs_person"


def test_worker_leaves_old_failures_and_nights_alone():
    site = Site(auto_contact=True)
    site.fake.add("L1", "CUSTOMER_NOT_REACHABLE", "en")
    site.now = datetime(2026, 12, 24, 18, 0, tzinfo=IST)
    site.worker.poll()
    site.worker.contact()
    assert site.store.shipment("L1")["status"] == "new"
    assert quiet_hours(datetime(2026, 12, 24, 23, 0, tzinfo=IST)) and not quiet_hours(datetime(2026, 12, 24, 12, 0, tzinfo=IST))


def test_worker_finishes_a_stuck_booking(site):
    awb, cid, _ = site.chat()
    site.agent.reply(cid, "tomorrow evening")
    site.fake.pick_fault = lambda: "500"
    site.agent.reply(cid, "yes")
    site.fake.pick_fault = lambda: None
    site.worker.retry_writes()
    assert site.fake.ships[awb]["timeline"] == ["reattempt"]
    assert "booked" in site.store.messages(cid)[-1]["text"]


def test_one_broken_job_does_not_stop_the_others(site):
    ran = []
    site.worker.jobs = [("bad", 1, lambda: 1 / 0), ("good", 1, lambda: ran.append(1))]
    site.worker._due = {"bad": 0, "good": 0}
    site.worker.tick(1)
    assert ran == [1]


def test_throttle():
    now = [0.0]
    t = Throttle(2, 10, clock=lambda: now[0])
    assert [t.allow("a") for _ in range(3)] == [True, True, False] and t.allow("b")
    now[0] = 11
    assert t.allow("a")


def test_security_headers(site):
    headers = site.visitor().get("/").headers
    assert "frame-ancestors 'none'" in headers["content-security-policy"] and headers["x-content-type-options"] == "nosniff"


def test_waiting_chats_do_not_freeze_the_site(site):
    gate, waiting = threading.Event(), threading.Semaphore(0)

    def slow_start(*_, **__):
        waiting.release()
        gate.wait(20)
        return "x", []

    site.agent.start = slow_start
    with TestClient(site.app) as http, ThreadPoolExecutor(60) as pool:
        jobs = [pool.submit(http.post, "/api/eval/conversations", json={"awb": "E1", "tms_api_key": "k"}) for _ in range(60)]
        try:
            assert all(waiting.acquire(timeout=5) for _ in range(60))
            assert http.get("/health").status_code == 200
        finally:
            gate.set()
        assert {job.result().status_code for job in jobs} == {200}


@pytest.mark.parametrize("source,written", [("eval", ["reattempt"]), ("demo", [])])
def test_hooks_wait_for_the_write_when_the_minute_is_full(site, source, written):
    awb, cid, _ = site.chat(source=source)
    site.agent.reply(cid, "tomorrow evening")
    for _ in range(26):                                      # with the two reads of start(), the minute is used up
        site.app.state.tms_for("own").get_shipment(awb)
    site.agent.reply(cid, "yes")
    assert site.fake.ships[awb]["timeline"] == written


def test_changing_the_ip_does_not_give_more_password_guesses(site):
    codes = []
    for i in range(205):
        browser = TestClient(site.app, headers=ORIGIN, client=(f"10.0.0.{i}", 5000))
        codes.append(browser.post("/login", data={"username": "admin", "password": f"guess{i}"}).status_code)
    assert codes == [401] * 200 + [429] * 5
    assert site.visitor("admin").get("/inbox").status_code == 200          # the one-click demo still works


@pytest.mark.parametrize("on_render", [True, False])
def test_the_visitor_ip_comes_from_cloudflare_only_on_render(on_render):
    site = Site(render=on_render)
    codes = []
    for i in range(35):
        browser = TestClient(site.app, headers={**ORIGIN, "cf-connecting-ip": "1.2.3.4"}, client=(f"10.0.1.{i}", 5000))
        codes.append(browser.post("/demo-login/desk", follow_redirects=False).status_code)
    assert codes.count(429) == (15 if on_render else 0)


def test_a_demo_chat_answers_soon_when_the_tms_is_busy(site):
    import httpx
    site.app.state.tms_for("own")._http = httpx.Client(base_url="http://tms", transport=httpx.MockTransport(
        lambda r: httpx.Response(429, headers={"Retry-After": "60"})))
    started = site.clock()
    assert site.visitor().post("/demo-chat", data={"language": "en"}).status_code == 503
    assert site.clock() - started < 25
